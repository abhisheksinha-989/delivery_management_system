from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from requests import Session

from app.config import app_settings
from app.database.models import TagName
from app.utils import TEMPLATE_DIR

from ..dependencies import DeliveryPartnerDep, SellerDep, SessionDep, ShipmentServiceDep, UserDep
from ..schemas.shipment import ShipmentCreate, ShipmentRead, ShipmentUpdate

router = APIRouter(prefix="/shipment", tags=["Shipment"])

templates = Jinja2Templates(TEMPLATE_DIR)


@router.get("/", response_model=ShipmentRead)
async def get_shipment(id: UUID, user: UserDep, service: ShipmentServiceDep):
    return await service.get_for_user(id, user)


### Public tracking page (the link is emailed to the customer)
@router.get("/track", response_class=HTMLResponse, include_in_schema=False)
async def get_tracking(request: Request, id: UUID, service: ShipmentServiceDep):
    shipment = await service.get(id)

    if shipment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Given id doesn't exist!",
        )

    zone = ZoneInfo(app_settings.DISPLAY_TIMEZONE)

    context = shipment.model_dump()
    context["status"] = shipment.status
    context["partner"] = shipment.delivery_partner.name
    context["created_at"] = shipment.created_at.astimezone(zone)
    eta = shipment.estimated_delivery
    context["estimated_delivery"] = eta.astimezone(zone) if eta else None
    context["timeline"] = [
        {
            "status": event.status,
            "description": event.description,
            "created_at": event.created_at.astimezone(zone),
        }
        for event in reversed(shipment.timeline)
    ]

    return templates.TemplateResponse(request=request, name="track.html", context=context)


@router.post("/", response_model=ShipmentRead)
async def submit_shipment(
    seller: SellerDep,
    shipment: ShipmentCreate,
    service: ShipmentServiceDep,
):
    return await service.add(shipment, seller)


### Delivery partner only
@router.patch("/", response_model=ShipmentRead)
async def update_shipment(
    id: UUID,
    shipment_update: ShipmentUpdate,
    partner: DeliveryPartnerDep,
    service: ShipmentServiceDep,
):
    if not shipment_update.model_dump(exclude_none=True):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No data provided to update",
        )

    return await service.update(id, shipment_update, partner)

## Get all shipments with a tag
@router.get("/tagged",response_model=list[ShipmentRead])
async def get_shipments_with_tag(
    tag_name: TagName,
    session: SessionDep,
):
    tag = await tag_name.tag(session)
    return tag.shipments
    

## Add a tag to a shipment
@router.get("/tag", response_model=ShipmentRead)
async def add_tag_to_shipment(
    id: UUID,
    tag: TagName,
    seller: SellerDep,
    service: ShipmentServiceDep,
):
    return await service.add_tag(id, tag, seller)


## Remove a tag from a shipment
@router.delete("/tag", response_model=ShipmentRead)
async def remove_tag_from_shipment(
    id: UUID,
    tag: TagName,
    seller: SellerDep,
    service: ShipmentServiceDep,
):
    return await service.remove_tag(id, tag, seller)


@router.delete("/")
async def delete_shipment(
    id: UUID,
    seller: SellerDep,
    service: ShipmentServiceDep,
) -> dict[str, str]:
    await service.delete(id, seller)
    return {"detail": f"Shipment with id #{id} is deleted!"}


@router.post("/cancel", response_model=ShipmentRead)
async def cancel_shipment(id: UUID, seller: SellerDep, service: ShipmentServiceDep):
    return await service.cancel(id, seller)


@router.get("/review", response_class=HTMLResponse, include_in_schema=False)
async def submit_review_page(request: Request, token: str):
    return templates.TemplateResponse(
        request=request,
        name="review.html",
        context={
            "review_url": f"http://{app_settings.APP_DOMAIN}/shipment/review?token={token}"
        },
    )

@router.post("/review")
async def submit_review(
    token: str,
    rating: Annotated[int, Form(ge=1, le=5)],
    service: ShipmentServiceDep,
    comment: Annotated[str | None, Form()] = None,
):
    await service.rate(token, rating, comment)
    return {"detail": "Review submitted"}