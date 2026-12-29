import logging
from time import perf_counter

from fastapi import FastAPI, Request
from scalar_fastapi import get_scalar_api_reference

from app.api.router import master_router
from app.core.exceptions import add_exception_handlers
from app.core.logging import setup_logging

setup_logging()
logger = logging.getLogger(__name__)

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

app = FastAPI(title="FastShip", description=description, version="0.1.0")

app.include_router(master_router)
add_exception_handlers(app)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = perf_counter()
    response = await call_next(request)
    took = (perf_counter() - start) * 1000

    logger.info(
        "%s %s -> %s (%.0f ms)",
        request.method, request.url.path, response.status_code, took,
    )
    return response


@app.get("/scalar", include_in_schema=False)
def get_scalar_docs():
    return get_scalar_api_reference(openapi_url=app.openapi_url, title="Scalar API")
