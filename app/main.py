from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from scalar_fastapi import get_scalar_api_reference

from app.api.router import master_router
from app.core.exceptions import add_exception_handlers

# The schema is managed by Alembic only: run `alembic upgrade head`
app = FastAPI()
app.include_router(master_router)

# one handler covers every subclass of FastShipError
add_exception_handlers(app)


@app.get("/custom", response_class=HTMLResponse)
def get_custom_response():
    return HTMLResponse(content="<body><h1>Shipment</h1></body>")


@app.get("/scalar", include_in_schema=False)
def get_scalar_docs():
    return get_scalar_api_reference(openapi_url=app.openapi_url, title="Scalar API")