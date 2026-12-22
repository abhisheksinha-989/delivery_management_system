from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Shipment, ShipmentEvent, ShipmentStatus
from app.services.base import BaseService


class ShipmentEventService(BaseService[ShipmentEvent]):
    def __init__(self, session: AsyncSession):
        super().__init__(ShipmentEvent, session)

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

        event = ShipmentEvent(
            location=location,
            status=status,
            description=description,
            shipment=shipment,
            shipment_id=shipment.id,
        )
        return await self._add(event)
    
    async def get_latest_event(self, shipment: Shipment):
        timeline = shipment.timeline
        timeline.sort(key=lambda event: event.created_at)
        return timeline[-1]
    
    def _generate_description(self, status: ShipmentStatus, location: ShipmentStatus):
        match status:
            case ShipmentStatus.placed:
                return "assigned delivery partner"
            case ShipmentStatus.out_for_delivery:
                return "shipment out for delivery"
            case ShipmentStatus.delivered:
                return "successfully delivered"
            case ShipmentStatus.cancelled:
                return " cancelled by seller"
            case _: # and ShipmentStatus.in_transit
                return f"Scanned at {location}"