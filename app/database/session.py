from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlmodel import SQLModel, Session

engine = create_engine(
    url="sqlite:///sqlite.db",
    echo=True,
    connect_args={"check_same_thread": False}
)

from app.database.models import Shipment

def create_db_tables():
    from app.database.models import Shipment
    SQLModel.metadata.create_all(bind=engine)
    


def get_session():
    with Session(bind=engine) as session:
        yield session
        
SessionDep = Annotated[Session, Depends(get_session)]