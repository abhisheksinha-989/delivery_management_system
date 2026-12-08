from fastapi import FastAPI
from scalar_fastapi import get_scalar_api_reference
from typing import Any

app = FastAPI()

shipment = {
    12701: {
        "weight": 0.6,
        "content": " glassware",
        "status": "placed"
    },
    12702: {
        "weight": 1.2,
        "content": "ceramic plates",
        "status": "shipped"
    },
    12703: {
        "weight": 0.35,
        "content": "cutlery set",
        "status": "pending"
    },
    12704: {
        "weight": 2.8,
        "content": "cast iron pan",
        "status": "delivered"
    },
    12705: {
        "weight": 0.9,
        "content": "wine glasses",
        "status": "processing"
    },
    12706: {
        "weight": 1.5,
        "content": "serving bowls",
        "status": "returned"
    },
    12707: {
        "weight": 0.45,
        "content": "tea cups",
        "status": "placed"
    }
}

@app.get("/shipment/latest")
def get_latest_shipment():
    id = max(shipment.keys())
    return shipment[id]

@app.get('/shipment/{id}')
def get_shipment(id: int) -> dict[str, Any]:
    if id not in shipment:
        return {"detail": "Given id doesn't exist!"}
    return shipment[id]

# scalar    
@app.get("/scalar",include_in_schema=False)
def get_scaler_docs():
    return get_scalar_api_reference(
        openapi_url=app.openapi_url,
        title="Scalar API",
    )