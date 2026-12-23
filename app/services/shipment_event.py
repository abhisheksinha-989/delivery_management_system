from fastapi import BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Shipment, ShipmentEvent, ShipmentStatus
from app.services.base import BaseService
from app.services.notification import NotificationService

# status -> (subject, template). Statuses not listed send no email.
EMAIL_TEMPLATES: dict[ShipmentStatus, tuple[str, str]] = {
    ShipmentStatus.placed: (
        "Your Order is Shipped",
        "mail_placed.html",
    ),
    ShipmentStatus.out_for_delivery: (
        "Your Order is Arriving",
        "mail_out_for_delivery.html",
    ),
    ShipmentStatus.delivered: (
        "Your Order is Delivered",
        "mail_delivered.html",
    ),
    ShipmentStatus.cancelled: (
        "Your Order is Cancelled",
        "mail_cancelled.html",
    ),
}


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
        # Missing values are carried over from the latest event
        last = shipment.timeline[-1] if shipment.timeline else None

        if location is None and last:
            location = last.location
        if status is None and last:
            status = last.status

        if location is None or status is None:
            raise ValueError("The first event needs a location and a status")

        # Read this before adding the event, so a repeated status sends no email
        status_changed = last is None or status != last.status

        event = ShipmentEvent(
            location=location,
            status=status,
            description=description or self._generate_description(status, location),
            shipment=shipment,
            shipment_id=shipment.id,
        )

        event = await self._add(event)

        if status_changed:
            await self._notify(shipment, status)

        return event

    async def get_latest_event(self, shipment: Shipment):
        timeline = shipment.timeline
        timeline.sort(key=lambda event: event.created_at)
        return timeline[-1]

    def _generate_description(self, status: ShipmentStatus, location: int):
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
                return f"Scanned at {location}"

    async def _notify(self, shipment: Shipment, status: ShipmentStatus):
        email = shipment.client_contact_email
        if email is None or status not in EMAIL_TEMPLATES:
            return

        subject, template_name = EMAIL_TEMPLATES[status]

        await self.notification_service.send_email_with_template(
            recipients=[email],
            subject=subject,
            # Each template uses only the variables it needs
            context={
                "seller": shipment.seller.name,
                "partner": shipment.delivery_partner.name,
            },
            template_name=template_name,
        )