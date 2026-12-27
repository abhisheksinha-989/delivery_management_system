from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    oauth2_scheme_partner,
    oauth2_scheme_seller,
    optional_partner,
    optional_seller,
)
from app.database.models import DeliveryPartner, Seller
from app.database.redis import is_jti_blacklisted
from app.database.session import get_session
from app.services.delivery_partner import DeliveryPartnerService
from app.services.seller import SellerService
from app.services.shipment import ShipmentService
from app.services.shipment_event import ShipmentEventService
from app.utils import decode_access_token, password_fingerprint

SessionDep = Annotated[AsyncSession, Depends(get_session)]

_MODELS = {"seller": Seller, "partner": DeliveryPartner}


def _unauthenticated() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired access token",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def _get_access_token(token: str, role: str | None = None) -> dict:
    data = decode_access_token(token)

    if data is None or data.get("role") not in _MODELS or await is_jti_blacklisted(data["jti"]):
        raise _unauthenticated()

    if role and data["role"] != role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"This action needs a {role} account",
        )

    return data


async def _load_user(data: dict, session: AsyncSession):
    user = await session.get(_MODELS[data["role"]], UUID(data["user"]["id"]))

    if user is None or data.get("pv") != password_fingerprint(user.password_hash):
        raise _unauthenticated()

    return user


async def get_seller_access_token(
    token: Annotated[str, Depends(oauth2_scheme_seller)],
) -> dict:
    return await _get_access_token(token, "seller")


async def get_partner_access_token(
    token: Annotated[str, Depends(oauth2_scheme_partner)],
) -> dict:
    return await _get_access_token(token, "partner")


async def get_current_seller(
    token_data: Annotated[dict, Depends(get_seller_access_token)],
    session: SessionDep,
):
    return await _load_user(token_data, session)


async def get_current_partner(
    token_data: Annotated[dict, Depends(get_partner_access_token)],
    session: SessionDep,
):
    return await _load_user(token_data, session)


async def get_current_user(
    session: SessionDep,
    seller_token: Annotated[str | None, Depends(optional_seller)],
    partner_token: Annotated[str | None, Depends(optional_partner)],
):
    token = seller_token or partner_token

    if not token:
        raise _unauthenticated()

    return await _load_user(await _get_access_token(token), session)


def get_shipment_service(session: SessionDep):
    return ShipmentService(session, DeliveryPartnerService(session), ShipmentEventService())


def get_seller_service(session: SessionDep):
    return SellerService(session)


def get_delivery_partner_service(session: SessionDep):
    return DeliveryPartnerService(session)


SellerDep = Annotated[Seller, Depends(get_current_seller)]
DeliveryPartnerDep = Annotated[DeliveryPartner, Depends(get_current_partner)]
UserDep = Annotated[Seller | DeliveryPartner, Depends(get_current_user)]
ShipmentServiceDep = Annotated[ShipmentService, Depends(get_shipment_service)]
SellerServiceDep = Annotated[SellerService, Depends(get_seller_service)]
DeliveryPartnerServiceDep = Annotated[DeliveryPartnerService, Depends(get_delivery_partner_service)]
