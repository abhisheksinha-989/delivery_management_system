from fastapi import FastAPI, HTTPException,status
from scalar_fastapi import get_scalar_api_reference
from typing import Any

app = FastAPI()

shipments = {
    12701: { "weight": 0.6, "content": " glassware", "status": "placed"},
    12702: { "weight": 1.2, "content": "ceramic plates", "status": "shipped"},
    12703: { "weight": 0.35, "content": "cutlery set", "status": "pending"},
    12704: { "weight": 2.8, "content": "cast iron pan", "status": "delivered"},
    12705: { "weight": 0.9, "content": "wine glasses", "status": "processing"},
    12706: { "weight": 1.5, "content": "serving bowls", "status": "returned"},
    12707: { "weight": 0.45, "content": "tea cups", "status": "placed"}
}


@app.get('/shipment', status_code=status.HTTP_200_OK)
def get_shipment(id: int | None = None) -> dict[str, Any]:
    if not id:
        id = max(shipments.keys())
        return shipments[id]
    if id not in shipments:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Given id doesn't exist!"
        )
    
    return shipments[id]

@app.post('/shipment')
def submit_shipment(weight: float, data: dict[str, str]) -> dict[str, Any]:
    content = data["content"]
    # validate weight
    if weight > 25:
        raise HTTPException(
            status_code=status.HTTP_406_NOT_ACCEPTABLE,
            detail="Maxium weight limit is 25 kg."
        )
    new_id = max(shipments.keys()) + 1
    shipments[new_id] = {
        "content": content,
        "weight": weight,
        "status": "placed"
    }
    return {"id": new_id}

@app.put("/shipment")
def shipment_update(
    id: int, 
    content: str, 
    weight: float, 
    status: str,
    ) -> dict[str, Any]:
    
    shipments[id] = {
        "content": content,
        "weight": weight,
        "status": status,
    }
    return shipments[id]

@app.patch("/shipment")
def patch_shipment(
    id: int, 
    body: dict[str, Any]
):
    shipment = shipments[id]
    # Update the provided fields
    shipment.update(body)
    
    shipments[id] = shipment
    return shipment

@app.delete("/shipment")
def delete_shipment(id: int) -> dict[str, str]:
    shipments.pop(id)
    return {"detail": f"Shipment with id #{id} is deleted!"}

# Scalar API Documentation    
@app.get("/scalar",include_in_schema=False)
def get_scaler_docs():
    return get_scalar_api_reference(
        openapi_url=app.openapi_url,
        title="Scalar API",
    )