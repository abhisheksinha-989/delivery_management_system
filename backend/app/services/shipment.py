import logging
from datetime import timedelta
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, select

from app.api.schemas.shipment import ShipmentCreate, ShipmentUpdate
from app.core.exceptions import (
    ClientNotAuthorized,
    EntityNotFound,
    InvalidLinkToken,
    InvalidStatusTransition,
    InvalidVerificationCode,
    MissingZipCode,
    ReviewAlreadySubmitted,
    ShipmentNotDelivered,
    TagNotOnShipment,
    TooManyAttempts,
    VerificationCodeRequired,
)
from app.database.models import (
    DeliveryPartner,
    Review,
    Seller,
    Shipment,
    ShipmentStatus,
    ShipmentTag,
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

logger = logging.getLogger(__name__)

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

        # lock the row when we're about to change it
        if lock:
            statement = statement.with_for_update().execution_options(populate_existing=True)

        shipment = await self.session.scalar(statement)

        if shipment is None:
            raise EntityNotFound("Shipment not found")

        return shipment

    async def _get_for_seller(self, id: UUID, seller: Seller) -> Shipment:
        # locked, since every caller goes on to modify it
        shipment = await self._get_or_404(id, lock=True)

        if shipment.seller_id != seller.id:
            raise ClientNotAuthorized()

        return shipment

    async def get_for_user(self, id: UUID, user: Seller | DeliveryPartner) -> Shipment:
        shipment = await self._get_or_404(id)
        owner = shipment.seller_id if isinstance(user, Seller) else shipment.delivery_partner_id

        if owner != user.id:
            raise ClientNotAuthorized()

        return shipment

    async def list_by_tag(self, tag_name: TagName, user: Seller | DeliveryPartner):
        owner = Shipment.seller_id if isinstance(user, Seller) else Shipment.delivery_partner_id
        statement = (
            select(Shipment)
            .join(ShipmentTag)
            .join(Tag)
            .where(col(Tag.name) == tag_name, col(owner) == user.id)
        )
        return (await self.session.scalars(statement)).all()

    def _check_transition(
        self, current: ShipmentStatus | None, new: ShipmentStatus | None
    ):
        if current is None:
            raise InvalidStatusTransition("Shipment has no status history")

        # delivered and cancelled are final, not even a location update
        if not TRANSITIONS[current] or (new and new not in TRANSITIONS[current]):
            raise InvalidStatusTransition(
                f"Cannot change a {current.value} shipment"
                + (f" to {new.value}" if new else "")
            )

    async def add(self, shipment_create: ShipmentCreate, seller: Seller) -> Shipment:
        if seller.zip_code is None:
            raise MissingZipCode()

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
        logger.info("Shipment %s placed, partner %s", shipment.id, shipment.delivery_partner_id)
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
            raise ClientNotAuthorized()

        new_status = shipment_update.status
        self._check_transition(shipment.status, new_status)

        if new_status == S.delivered:
            await self._check_code(shipment.id, shipment_update.verification_code)

        if shipment_update.estimated_delivery:
            shipment.estimated_delivery = shipment_update.estimated_delivery

        # these two aren't columns on the event
        event_data = shipment_update.model_dump(
            exclude_none=True,
            exclude={"estimated_delivery", "verification_code"},
        )
        if event_data:
            shipment.timeline.append(self.event_service.create(shipment, **event_data))

        await self.session.commit()
        logger.info("Shipment %s updated, status %s", shipment.id, shipment.status.value)

        if new_status == S.delivered:
            await delete_shipment_verification_code(shipment.id)

        if new_status:
            await self.event_service.notify(shipment, new_status)

        return shipment

    async def _check_code(self, id: UUID, code: int | None) -> None:
        if code is None:
            raise VerificationCodeRequired()

        if await count_code_attempt(id) > MAX_CODE_ATTEMPTS:
            logger.warning("Too many code attempts on shipment %s", id)
            raise TooManyAttempts()

        if not await is_valid_verification_code(id, code):
            raise InvalidVerificationCode()

    async def _get_tag(self, tag_name: TagName) -> Tag:
        tag = await tag_name.tag(self.session)

        if tag is None:
            raise EntityNotFound("Tag not found")

        return tag

    async def add_tag(self, id: UUID, tag_name: TagName, seller: Seller) -> Shipment:
        shipment = await self._get_for_seller(id, seller)

        tag = await self._get_tag(tag_name)
        if tag not in shipment.tags:
            shipment.tags.append(tag)

        return await self._update(shipment)

    async def remove_tag(self, id: UUID, tag_name: TagName, seller: Seller) -> Shipment:
        shipment = await self._get_for_seller(id, seller)

        tag = await self._get_tag(tag_name)
        if tag not in shipment.tags:
            raise TagNotOnShipment()

        shipment.tags.remove(tag)
        return await self._update(shipment)

    async def rate(self, token: str, rating: int, comment: str | None) -> None:
        token_data = decode_url_safe_token(token, salt="review", expiry=timedelta(days=30))

        if not token_data:
            raise InvalidLinkToken("Invalid or expired review link")

        shipment = await self._get_or_404(UUID(token_data["id"]))

        if shipment.status != S.delivered:
            raise ShipmentNotDelivered()

        # grab the id now, rollback expires the object
        shipment_id = shipment.id
        self.session.add(Review(rating=rating, comment=comment or None, shipment_id=shipment_id))

        try:
            await self.session.commit()
        except IntegrityError:  # unique shipment_id
            await self.session.rollback()
            raise ReviewAlreadySubmitted()

        logger.info("Shipment %s rated %s/5", shipment_id, rating)

    async def cancel(self, id: UUID, seller: Seller) -> Shipment:
        shipment = await self._get_for_seller(id, seller)

        self._check_transition(shipment.status, S.cancelled)
        shipment.timeline.append(self.event_service.create(shipment, status=S.cancelled))
        await self.session.commit()
        logger.info("Shipment %s cancelled", shipment.id)

        await delete_shipment_verification_code(shipment.id)
        await self.event_service.notify(shipment, S.cancelled)

        return shipment

    async def delete(self, id: UUID, seller: Seller) -> None:
        shipment = await self._get_for_seller(id, seller)

        await self._delete(shipment)
        await delete_shipment_verification_code(id)
        logger.info("Shipment %s deleted", id)
