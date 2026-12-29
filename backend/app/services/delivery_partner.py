import logging
from typing import Sequence

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import any_, col, select

from app.api.schemas.delivery_partner import DeliveryPartnerCreate
from app.core.exceptions import DeliveryPartnerCapacityExceeded, DeliveryPartnerNotAvailable
from app.database.models import DeliveryPartner

from .user import UserService

logger = logging.getLogger(__name__)


class DeliveryPartnerService(UserService[DeliveryPartner]):
    role = "partner"

    def __init__(self, session: AsyncSession):
        super().__init__(DeliveryPartner, session)

    async def add(self, delivery_partner: DeliveryPartnerCreate):
        return await self._add_user(delivery_partner.model_dump())

    async def get_partners_for_assignment(self, zipcode: int) -> Sequence[DeliveryPartner]:
        # Row locks stop two requests from taking the last free slot
        statement = (
            select(DeliveryPartner)
            .where(
                zipcode == any_(DeliveryPartner.serviceable_zip_codes),
                col(DeliveryPartner.email_verified).is_(True),
            )
            .order_by(col(DeliveryPartner.id))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return (await self.session.scalars(statement)).all()

    async def assign_partner(self, destination: int) -> DeliveryPartner:
        partners = await self.get_partners_for_assignment(destination)

        if not partners:
            logger.warning("No partner covers zip %s", destination)
            raise DeliveryPartnerNotAvailable()

        # first one with a free slot wins
        for partner in partners:
            if partner.current_handling_capacity > 0:
                return partner

        logger.warning("All partners for zip %s are full", destination)
        raise DeliveryPartnerCapacityExceeded()

    async def update(self, partner: DeliveryPartner):
        partner = await self._update(partner)
        logger.info("Partner %s updated their profile", partner.id)
        return partner
