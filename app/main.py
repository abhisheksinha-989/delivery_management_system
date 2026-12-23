from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI
from scalar_fastapi import get_scalar_api_reference

from app.api.router import master_router
from app.database.session import create_db_tables
from app.services.notification import NotificationService


@asynccontextmanager
async def lifespan_handler(app: FastAPI):
    await create_db_tables()
    yield


app = FastAPI(
    # Server start/stop listener
    lifespan=lifespan_handler,
)

app.include_router(master_router)


@app.get("/mail")
async def send_test(tasks: BackgroundTasks):
    # send_email already queues the background task itself
    await NotificationService(tasks).send_email(
        recipients=["shipment@example.com"],
        subject="Test Mail Coming Through Once",
        body="You shouldn't be interested in every body..",
    )

    return {"detail": "Mail queued"}


### Scalar API Documentation
@app.get("/scalar", include_in_schema=False)
def get_scalar_docs():
    return get_scalar_api_reference(
        openapi_url=app.openapi_url,
        title="Scalar API",
    )