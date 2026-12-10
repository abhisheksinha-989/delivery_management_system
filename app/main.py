from enum import Enum
from typing import Any

from fastapi import FastAPI, HTTPException,status
from scalar_fastapi import get_scalar_api_reference

from app.schemas import ShipmentRead,ShipmentCreate,ShipmentUpdate,ShipmentStatus
from app.database import Database

app = FastAPI()

db = Database()

# Read a shipment by id
@app.get('/shipment', response_model=ShipmentRead)
def get_shipment(id: int):
    # Check for shipment with given id
    shipment = db.get(id)
    
    if shipment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Given id doesn't exist!"
        )
    return shipment

# Create a new shipment with content and weight
@app.post('/shipment')
def submit_shipment(shipment: ShipmentCreate) -> dict[str, Any]:
    # Create and assign shipment a new id
    new_id = db.create(shipment)
    return {"id": new_id}

## Update fields of a shipment
@app.patch("/shipment", response_model=ShipmentRead)
def update_shipment(id: int, shipment: ShipmentUpdate):
    # Update the provided fields
    if db.get(id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Given id doesn't exist!",
        )
    return db.update(id, shipment)

## Delete a shipment by id
@app.delete("/shipment")
def delete_shipment(id: int):
    # Remove from datastore
    db.delete(id)
    return {"detail": f"Shipment with id #{id} is deleted!"}

# Scalar API Documentation    
@app.get("/scalar",include_in_schema=False)
def get_scaler_docs():
    return get_scalar_api_reference(
        openapi_url=app.openapi_url,
        title="Scalar API",
    )