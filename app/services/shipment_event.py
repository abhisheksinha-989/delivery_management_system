from random import randint
from typing import Any
from fastapi import BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import app_settings
from app.database.models import Shipment, ShipmentEvent, ShipmentStatus
from app.database.redis import add_shipment_verification_code
from app.services.base import BaseService
from app.services.notification import NotificationService
from app.utils import generate_url_safe_token


class ShipmentEventService(BaseService[ShipmentEvent]):
    def __init__(self, session: AsyncSession, tasks: BackgroundTasks):
        super().__init__(ShipmentEvent, session)
        self.notification_service = NotificationService(tasks)

    async def add(
        self,
        shipment: Shipment,
        location: int | None = None,
        status: ShipmentStatus | None = None,
        description: str | None = None,
    ) -> ShipmentEvent:
        status_given = status is not None  # new line

        if location is None or status is None:
            last_event = await self.get_latest_event(shipment)

            location = last_event.location if location is None else location
            status = last_event.status if status is None else status

        new_event = ShipmentEvent(
            location=location,
            status=status,
            description=description
            or self._generate_description(status, location),
            shipment_id=shipment.id,
        )

        if status_given:  # changed
            await self._notify(shipment, status)

        return await self._add(new_event)

    async def get_latest_event(self, shipment: Shipment) -> ShipmentEvent:
        return max(shipment.timeline, key=lambda event: event.created_at)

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

            case _:  # ShipmentStatus.in_transit
                return f"scanned at {location}"

    async def _notify(self, shipment: Shipment, status: ShipmentStatus):
        context: dict[str, Any] = {}

        match status:
            case ShipmentStatus.placed:
                subject = "Your Order is Shipped 🚛"
                context["id"] = shipment.id
                context["seller"] = shipment.seller.name
                context["partner"] = shipment.delivery_partner.name
                template_name = "mail_placed.html"

            case ShipmentStatus.out_for_delivery:
                subject = "Your Order is Arriving Soon 🛵"
                template_name = "mail_out_for_delivery.html"

                code = randint(100_000, 999_999)
                await add_shipment_verification_code(shipment.id, code)

                if shipment.client_contact_phone:
                    await self.notification_service.send_telegram(
                        f"Your order is arriving soon! Share the code {code} "
                        "with the delivery executive to receive your package."
                    )
                else:
                    context["verification_code"] = code

            case ShipmentStatus.delivered:
                subject = "Your Order is Delivered ✅"
                context["seller"] = shipment.seller.name
                token = generate_url_safe_token(
                    {"id": str(shipment.id)}, salt="review"
                )
                context["review_url"] = (
                    f"http://{app_settings.APP_DOMAIN}/shipment/review?token={token}"
                )
                template_name = "mail_delivered.html"

            case ShipmentStatus.cancelled:
                subject = "Your Order is Cancelled ❌"
                template_name = "mail_cancelled.html"

            case _:  # no email for in_transit
                return

        await self.notification_service.send_email_with_template(
            recipients=[shipment.client_contact_email],
            subject=subject,
            context=context,
            template_name=template_name,
        )