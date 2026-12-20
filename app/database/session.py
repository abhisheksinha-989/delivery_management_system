from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from app.config import db_settings

engine = create_async_engine(url=db_settings.POSTGRES_URL, echo=True)
async_session = async_sessionmaker(bind=engine, expire_on_commit=False)


async def create_db_tables():
    async with engine.begin() as connection:
        from app.database.models import Shipment, Seller # noqa: F401
        await connection.run_sync(SQLModel.metadata.create_all)


async def get_session():
    async with async_session() as session:
        yield session


