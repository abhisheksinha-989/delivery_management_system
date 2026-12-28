from datetime import timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, select

from app.api.schemas.shipment import ShipmentCreate, ShipmentUpdate
from app.database.models import (
    DeliveryPartner,
    Review,
    Seller,
    Shipment,
    ShipmentStatus,
    Tag,
    TagName,
)
from app.database.redis import (
    MAX_CODE_ATTEMPTS,
    count_code_attempt,
    delete_shipment_verification_code,
    is_valid_verification_code,
)
from app.services.shipment_event import ShipmentEventService
from app.utils import decode_url_safe_token, utcnow

from .base import BaseService
from .delivery_partner import DeliveryPartnerService

S = ShipmentStatus

# current status -> statuses it may move to
TRANSITIONS = {
    S.placed: {S.in_transit, S.cancelled},
    S.in_transit: {S.in_transit, S.out_for_delivery, S.cancelled},
    # out_for_delivery again = new code; in_transit = failed attempt
    S.out_for_delivery: {S.out_for_delivery, S.in_transit, S.delivered, S.cancelled},
    S.delivered: set(),
    S.cancelled: set(),
}


def _forbidden() -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your shipment")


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

    async def get(self, id: UUID) -> Shipment | None:
        return await self._get(id)

    async def _get_or_404(self, id: UUID, lock: bool = False) -> Shipment:
        statement = select(Shipment).where(col(Shipment.id) == id)

        if lock:
            statement = statement.with_for_update().execution_options(populate_existing=True)

        shipment = await self.session.scalar(statement)

        if shipment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Shipment not found",
            )

        return shipment

    async def get_for_user(self, id: UUID, user: Seller | DeliveryPartner) -> Shipment:
        shipment = await self._get_or_404(id)

        if user.id not in (shipment.seller_id, shipment.delivery_partner_id):
            raise _forbidden()

        return shipment

    def _check_transition(
        self, current: ShipmentStatus | None, new: ShipmentStatus | None
    ):
        if current is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Shipment has no status history",
            )

        if not TRANSITIONS[current] or (new and new not in TRANSITIONS[current]):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot change a {current.value} shipment"
                + (f" to {new.value}" if new else ""),
            )

    async def add(self, shipment_create: ShipmentCreate, seller: Seller) -> Shipment:
        if seller.zip_code is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Seller has no zip code",
            )

        partner = await self.partner_service.assign_partner(shipment_create.destination)

        shipment = Shipment(
            **shipment_create.model_dump(),
            estimated_delivery=utcnow() + timedelta(days=3),
            seller_id=seller.id,
            delivery_partner_id=partner.id,
        )
        event = self.event_service.create(
            shipment,
            location=seller.zip_code,
            status=S.placed,
            description=f"assigned to {partner.name}",
        )
        shipment.timeline.append(event)

        # shipment and first event are saved together
        shipment = await self._add(shipment)
        await self.event_service.notify(shipment, S.placed)

        return shipment

    async def update(
        self,
        id: UUID,
        shipment_update: ShipmentUpdate,
        partner: DeliveryPartner,
    ) -> Shipment:
        shipment = await self._get_or_404(id, lock=True)

        if shipment.delivery_partner_id != partner.id:
            raise _forbidden()

        new_status = shipment_update.status
        self._check_transition(shipment.status, new_status)

        if new_status == S.delivered:
            await self._check_code(shipment.id, shipment_update.verification_code)

        if shipment_update.estimated_delivery:
            shipment.estimated_delivery = shipment_update.estimated_delivery

        event_data = shipment_update.model_dump(
            exclude_none=True,
            exclude={"estimated_delivery", "verification_code"},
        )
        if event_data:
            shipment.timeline.append(self.event_service.create(shipment, **event_data))

        await self.session.commit()

        if new_status == S.delivered:
            await delete_shipment_verification_code(shipment.id)

        if new_status:
            await self.event_service.notify(shipment, new_status)

        return shipment

    async def _check_code(self, id: UUID, code: int | None) -> None:
        if code is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verification code is required",
            )

        if await count_code_attempt(id) > MAX_CODE_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many attempts. Send out_for_delivery again for a new code",
            )

        if not await is_valid_verification_code(id, code):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Wrong or expired verification code",
            )

    async def _get_tag(self, tag_name: TagName) -> Tag:
        tag = await tag_name.tag(self.session)

        if tag is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Tag not found",
            )

        return tag

    async def add_tag(self, id: UUID, tag_name: TagName, seller: Seller) -> Shipment:
        shipment = await self._get_or_404(id, lock=True)

        if shipment.seller_id != seller.id:
            raise _forbidden()

        tag = await self._get_tag(tag_name)
        if tag not in shipment.tags:
            shipment.tags.append(tag)

        return await self._update(shipment)

    async def remove_tag(self, id: UUID, tag_name: TagName, seller: Seller) -> Shipment:
        shipment = await self._get_or_404(id, lock=True)

        if shipment.seller_id != seller.id:
            raise _forbidden()

        tag = await self._get_tag(tag_name)
        if tag not in shipment.tags:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tag doesn't exist on shipment",
            )

        shipment.tags.remove(tag)
        return await self._update(shipment)

    async def rate(self, token: str, rating: int, comment: str | None) -> None:
        token_data = decode_url_safe_token(token, salt="review", expiry=timedelta(days=30))

        if not token_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired review link",
            )

        shipment = await self._get_or_404(UUID(token_data["id"]))

        if shipment.status != S.delivered:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Shipment is not delivered yet",
            )

        self.session.add(Review(rating=rating, comment=comment or None, shipment_id=shipment.id))

        try:
            await self.session.commit()
        except IntegrityError:  # unique shipment_id
            await self.session.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Review already submitted",
            )

    async def cancel(self, id: UUID, seller: Seller) -> Shipment:
        shipment = await self._get_or_404(id, lock=True)

        if shipment.seller_id != seller.id:
            raise _forbidden()

        self._check_transition(shipment.status, S.cancelled)
        shipment.timeline.append(self.event_service.create(shipment, status=S.cancelled))
        await self.session.commit()

        await delete_shipment_verification_code(shipment.id)
        await self.event_service.notify(shipment, S.cancelled)

        return shipment

    async def delete(self, id: UUID, seller: Seller) -> None:
        shipment = await self._get_or_404(id, lock=True)

        if shipment.seller_id != seller.id:
            raise _forbidden()

        await self._delete(shipment)
        await delete_shipment_verification_code(id)