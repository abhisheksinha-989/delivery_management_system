from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import db_settings

engine = create_async_engine(url=db_settings.POSTGRES_URL)
async_session = async_sessionmaker(bind=engine, expire_on_commit=False)


async def get_session():
    async with async_session() as session:
        yield session
