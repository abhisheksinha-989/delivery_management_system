from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel

from app.config import db_settings

engine = create_async_engine(
    url=db_settings.POSTGRES_URL,
    # Log sql queries
    echo=True,
)

async_session = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def create_db_tables():
    async with engine.begin() as connection:
        # Importing the models registers the tables on SQLModel.metadata
        from app.database import models  # noqa: F401

        await connection.run_sync(SQLModel.metadata.create_all)


# Session to interact with database
async def get_session():
    async with async_session() as session:
        yield session