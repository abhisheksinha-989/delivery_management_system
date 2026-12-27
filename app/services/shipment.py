from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.shipment import ShipmentCreate, ShipmentUpdate
from app.database.models import (
    DeliveryPartner,
    Review,
    Seller,
    Shipment,
    ShipmentStatus,
)
from app.database.redis import get_shipment_verification_code
from app.services.shipment_event import ShipmentEventService
from app.utils import decode_url_safe_token

from .base import BaseService
from .delivery_partner import DeliveryPartnerService


class ShipmentService(BaseService[Shipment]):
    def __init__(
        self,
        session: AsyncSession,
        partner_service: DeliveryPartnerService,
        event_service: ShipmentEventService,
    ):
        super().__init__(Shipment, session)
        self.partner_service = partner_service
        self.event_service = event_service

    # Get a shipment by id
    async def get(self, id: UUID) -> Shipment | None:
        return await self._get(id)

    async def _get_or_404(self, id: UUID) -> Shipment:
        shipment = await self.get(id)

        if shipment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Shipment not found",
            )

        return shipment

    def _check_seller(self, shipment: Shipment, seller: Seller) -> None:
        if shipment.seller_id != seller.id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authorized",
            )

    # Add a new shipment
    async def add(self, shipment_create: ShipmentCreate, seller: Seller) -> Shipment:
        if seller.zip_code is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Seller has no zip code",
            )

        new_shipment = Shipment(
            **shipment_create.model_dump(),
            estimated_delivery=datetime.now(timezone.utc) + timedelta(days=3),
            seller_id=seller.id,
        )
        # Assign delivery partner to the shipment
        partner = await self.partner_service.assign_shipment(new_shipment)
        # Add the delivery partner foreign key
        new_shipment.delivery_partner_id = partner.id

        shipment = await self._add(new_shipment)

        event = await self.event_service.add(
            shipment=shipment,
            location=seller.zip_code,
            status=ShipmentStatus.placed,
            description=f"assigned to {partner.name}",
        )
        shipment.timeline.append(event)

        return shipment

    # Update an existing shipment
    async def update(
        self,
        id: UUID,
        shipment_update: ShipmentUpdate,
        partner: DeliveryPartner,
    ) -> Shipment:
        shipment = await self._get_or_404(id)

        if shipment.delivery_partner_id != partner.id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authorized",
            )

        if shipment_update.status == ShipmentStatus.delivered:
            code = await get_shipment_verification_code(shipment.id)

            if code is None or code != str(shipment_update.verification_code):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Client not authorized",
                )

        if shipment_update.estimated_delivery:
            shipment.estimated_delivery = shipment_update.estimated_delivery

        event_data = shipment_update.model_dump(
            exclude_none=True,
            exclude={"estimated_delivery", "verification_code"},
        )

        if event_data:
            event = await self.event_service.add(shipment=shipment, **event_data)
            shipment.timeline.append(event)

        return await self._update(shipment)

    # Submit a review for a shipment
    async def rate(self, token: str, rating: int, comment: str | None) -> None:
        token_data = decode_url_safe_token(token, salt="review")

        if not token_data:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authorized",
            )

        shipment = await self._get_or_404(UUID(token_data["id"]))

        if shipment.review is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Review already submitted",
            )

        self.session.add(
            Review(
                rating=rating,
                comment=comment or None,
                shipment_id=shipment.id,
            )
        )
        await self.session.commit()

    # Cancel a shipment
    async def cancel(self, id: UUID, seller: Seller) -> Shipment:
        shipment = await self._get_or_404(id)
        self._check_seller(shipment, seller)

        event = await self.event_service.add(
            shipment=shipment,
            status=ShipmentStatus.cancelled,
        )
        shipment.timeline.append(event)

        return shipment

    # Delete a shipment
    async def delete(self, id: UUID, seller: Seller) -> None:
        shipment = await self._get_or_404(id)
        self._check_seller(shipment, seller)
        await self._delete(shipment)