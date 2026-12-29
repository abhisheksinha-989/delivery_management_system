from datetime import datetime
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, EmailStr, Field

from app.database.models import ShipmentEvent, ShipmentStatus, Tag


class BaseShipment(BaseModel):
    content: str
    weight: float = Field(gt=0, le=25)  # kg
    destination: int  # zip code


class ShipmentRead(BaseShipment):
    id: UUID
    timeline: list[ShipmentEvent]
    estimated_delivery: datetime | None
    tags: list[Tag]


class ShipmentCreate(BaseShipment):
    client_contact_email: EmailStr
    client_contact_phone: str | None = Field(default=None, max_length=15)


# everything optional, the partner sends only what changed
class ShipmentUpdate(BaseModel):
    location: int | None = None
    status: ShipmentStatus | None = None
    verification_code: int | None = None
    description: str | None = None
    estimated_delivery: AwareDatetime | None = None
