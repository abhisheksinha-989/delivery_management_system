from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI
from scalar_fastapi import get_scalar_api_reference

from app.api.router import master_router
from app.core.exceptions import add_exception_handlers

description = """
Delivery Management System for sellers and delivery agents

### Seller
- Submit shipment effortlessly
- Share tracking links with customers

### Delivery Agent
- Auto accept shipments
- Track and update shipment status
- Email and SMS notifications
"""


app = FastAPI(
    title="FastShip",
    description=description,
    version="0.1.0"
)

app.include_router(master_router)

# one handler covers every subclass of FastShipError
add_exception_handlers(app)

def get_id():
    return uuid4()

@app.get("/")
def read_root(id: Annotated[UUID, Depends(get_id)]):
    return {
        "detail": str(id),
        }

@app.get("/scalar", include_in_schema=False)
def get_scalar_docs():
    return get_scalar_api_reference(openapi_url=app.openapi_url, title="Scalar API")