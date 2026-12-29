import logging
from secrets import randbelow
from typing import Any

from app.config import app_settings
from app.core.exceptions import MissingZipCode
from app.database.models import Shipment, ShipmentEvent, ShipmentStatus
from app.database.redis import add_shipment_verification_code
from app.utils import generate_url_safe_token
from app.worker.tasks import send_email_with_template, send_telegram

logger = logging.getLogger(__name__)


class ShipmentEventService:
    """Builds events and sends notifications. ShipmentService does the commit."""

    def create(
        self,
        shipment: Shipment,
        location: int | None = None,
        status: ShipmentStatus | None = None,
        description: str | None = None,
    ) -> ShipmentEvent:
        # anything not passed in is carried over from the last event
        last = shipment.timeline[-1] if shipment.timeline else None
        status = status or (last.status if last else ShipmentStatus.placed)

        if location is None:
            location = last.location if last else shipment.seller.zip_code

        if location is None:
            raise MissingZipCode()

        return ShipmentEvent(
            location=location,
            status=status,
            description=description or self._generate_description(status, location),
            shipment_id=shipment.id,
        )

    def _generate_description(self, status: ShipmentStatus, location: int) -> str:
        match status:
            case ShipmentStatus.placed:
                return "assigned delivery partner"
            case ShipmentStatus.out_for_delivery:
                return "shipment out for delivery"
            case ShipmentStatus.delivered:
                return "successfully delivered"
            case ShipmentStatus.cancelled:
                return "cancelled by seller"
            case _:  # in_transit
                return f"scanned at {location}"

    async def notify(self, shipment: Shipment, status: ShipmentStatus):
        context: dict[str, Any] = {}

        match status:
            case ShipmentStatus.placed:
                subject = "Your Order is Shipped 🚛"
                context["track_url"] = (
                    f"http://{app_settings.APP_DOMAIN}/shipment/track?id={shipment.id}"
                )
                context["seller"] = shipment.seller.name
                context["partner"] = shipment.delivery_partner.name
                template_name = "mail_placed.html"

            case ShipmentStatus.out_for_delivery:
                subject = "Your Order is Arriving Soon 🛵"
                template_name = "mail_out_for_delivery.html"
                code = 100_000 + randbelow(900_000)
                await add_shipment_verification_code(shipment.id, code)
                context["verification_code"] = code

                # stand-in for SMS: goes to the one configured test chat
                if shipment.client_contact_phone:
                    send_telegram.delay(
                        f"FastShip order #{shipment.id.hex[-10:]}: your delivery code is {code}"
                    )

            case ShipmentStatus.delivered:
                subject = "Your Order is Delivered ✅"
                context["seller"] = shipment.seller.name
                token = generate_url_safe_token({"id": str(shipment.id)}, salt="review")
                context["review_url"] = (
                    f"http://{app_settings.APP_DOMAIN}/shipment/review?token={token}"
                )
                template_name = "mail_delivered.html"

            case ShipmentStatus.cancelled:
                subject = "Your Order is Cancelled ❌"
                template_name = "mail_cancelled.html"

            case _:  # no email for in_transit
                return

        send_email_with_template.delay(
            recipients=[shipment.client_contact_email],
            subject=subject,
            context=context,
            template_name=template_name,
        )
        logger.info("Queued %s mail for shipment %s", status.value, shipment.id)
