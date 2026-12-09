from enum import Enum
from typing import Any

from fastapi import FastAPI, HTTPException,status
from scalar_fastapi import get_scalar_api_reference

from app.schemas import ShipmentRead,ShipmentCreate,ShipmentUpdate,ShipmentStatus

app = FastAPI()

# Shipments datastore as dict
shipments = {
    12701: { "weight": 0.6, "content": "glassware", "status": "placed", "destination": 11201 },
    12702: { "weight": 1.2, "content": "ceramic plates", "status": "shipped", "destination": 11345 },
    12703: { "weight": 0.35, "content": "cutlery set", "status": "pending", "destination": 11432 },
    12704: { "weight": 2.8, "content": "cast iron pan", "status": "delivered", "destination": 11567 },
    12705: { "weight": 0.9, "content": "wine glasses", "status": "processing", "destination": 11689 },
    12706: { "weight": 1.5, "content": "serving bowls", "status": "returned", "destination": 11754 },
    12707: { "weight": 0.45, "content": "tea cups", "status": "placed", "destination": 11823 }
}

# Read a shipment by id
@app.get('/shipment', response_model=ShipmentRead)
def get_shipment(id: int):
    # Check for shipment with given id
    if id not in shipments:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Given id doesn't exist!"
        )
    return shipments[id]

# Create a new shipment with content and weight
@app.post('/shipment')
def submit_shipment(shipment: ShipmentCreate) -> dict[str, Any]:
    # Create and assign shipment a new id
    new_id = max(shipments.keys()) + 1
    # Add to shipments dict
    shipments[new_id] = {
        "content": shipment.content,
        "weight": shipment.weight,
        "status": "placed",
        "destination": shipment.destination
    }
    # Return id for later use
    return {"id": new_id}



## Update fields of a shipment
@app.patch("/shipment", response_model=ShipmentRead)
def update_shipment(id: int, body: ShipmentUpdate):
    # Update the provided fields
    shipments[id].update(body)
    return shipments[id]

## Delete a shipment by id
@app.delete("/shipment")
def delete_shipment(id: int):
    # Remove from datastore
    shipments.pop(id)
    return {"detail": f"Shipment with id #{id} is deleted!"}

# Scalar API Documentation    
@app.get("/scalar",include_in_schema=False)
def get_scaler_docs():
    return get_scalar_api_reference(
        openapi_url=app.openapi_url,
        title="Scalar API",
    )