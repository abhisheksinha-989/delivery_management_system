from contextlib import asynccontextmanager
import datetime

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from scalar_fastapi import get_scalar_api_reference

from app.api.router import master_router
from app.database.session import create_db_tables


@asynccontextmanager
async def lifespan_handler(app: FastAPI):
    await create_db_tables()
    yield


app = FastAPI(
    # Server start/stop listener
    lifespan=lifespan_handler,
)
app.include_router(master_router)

@app.get(
    "/custom", 
    response_class=HTMLResponse,
)
def get_custom_response():
    return HTMLResponse(content="<body><h1>Shipment</h1></body>")
    



### Scalar API Documentation
@app.get("/scalar", include_in_schema=False)
def get_scalar_docs():
    return get_scalar_api_reference(
        openapi_url=app.openapi_url,
        title="Scalar API",
    )
