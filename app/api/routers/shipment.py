from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from app.api.schemas.dependencies import SellerDep, ServiceDep
from app.api.schemas.shipment import ShipmentCreate, ShipmentRead, ShipmentUpdate
from app.database.models import Shipment

router = APIRouter(prefix="/shipment", tags=["Shipment"])


def not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Given id doesn't exist!",
    )


##### Read a shipment by id
@router.get("/", response_model=ShipmentRead)
async def get_shipment(id: UUID, service: ServiceDep):
    shipment = await service.get(id)
    if shipment is None:
        raise not_found()
    return shipment


#### Create a new shipment with content and weight
@router.post("/",response_model=ShipmentRead)
async def submit_shipment(
    seller: SellerDep, 
    shipment: ShipmentCreate, 
    service: ServiceDep) -> Shipment:
    return await service.add(shipment,seller)


#### Update fields of a shipment
@router.patch("/", response_model=ShipmentRead)
async def update_shipment(
    id: UUID, shipment_update: ShipmentUpdate, service: ServiceDep
):
    if not shipment_update.model_dump(exclude_none=True):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No data provided to update.",
        )
    shipment = await service.update(id, shipment_update)
    if shipment is None:
        raise not_found()
    return shipment


#### Delete a shipment by id
@router.delete("/")
async def delete_shipment(id: UUID, service: ServiceDep) -> dict[str, str]:
    if not await service.delete(id):
        raise not_found()
    return {"detail": f"Shipment with id #{id} is deleted!"}
