from datetime import datetime
from enum import Enum
from uuid import UUID, uuid4
import uuid

from pydantic import EmailStr
from rich import table
from sqlalchemy import ARRAY, INTEGER, CheckConstraint, DateTime
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import Column, Field, Relationship, SQLModel, select

from app.utils import utcnow

class TagName(str, Enum):
    EXPRESS = "express"
    STANDARD = "standard"
    FRAGILE = "fragile"
    HEAVY = "heavy"
    INTERNATIONAL = "international"
    DOMESTIC ="domestic"
    TEMPERATURE_CONTROLLED = "temperature_controlled"
    GIFT = "gift"
    RETURN = "return"
    DOCUMENTS = "documents"
    
    async def tag(self, session: AsyncSession):
        return await session.scalar(
            select(Tag).where(Tag.name == self.value)
        )

class ShipmentStatus(str, Enum):
    placed = "placed"
    in_transit = "in_transit"
    out_for_delivery = "out_for_delivery"
    delivered = "delivered"
    cancelled = "cancelled"


def _created_at():
    return Field(
        default_factory=utcnow,
        sa_column=Column(postgresql.TIMESTAMP(timezone=True)),
    )


def _id():
    return Field(default_factory=uuid4, sa_column=Column(postgresql.UUID, primary_key=True))

    
class ShipmentTag(SQLModel, table=True):
    __tablename__="shipment_tag" # pyright: ignore[reportAssignmentType]
    
    shipment_id: UUID = Field(
        foreign_key="shipment.id",
        primary_key=True,
    )
    tag_id: UUID = Field(
        foreign_key="tag.id",
        primary_key=True,
    )

class Tag(SQLModel, table=True):
    __tablename__="tag"  # pyright: ignore[reportAssignmentType]
    
    id: UUID = Field(
        sa_column=Column(
            postgresql.UUID,
            default=uuid4,
            primary_key=True,
        )
    )
    name: TagName
    instruction: str
    
    shipments: list["Shipment"] = Relationship(
        back_populates="tags",
        link_model=ShipmentTag,
        sa_relationship_kwargs={"lazy": "immediate"},
    )

class Shipment(SQLModel, table=True):
    __tablename__ = "shipment"  # pyright: ignore[reportAssignmentType]

    id: UUID = _id()
    created_at: datetime = _created_at()

    client_contact_email: EmailStr
    client_contact_phone: str | None = Field(default=None, max_length=15)

    content: str
    weight: float = Field(le=25)
    destination: int
    estimated_delivery: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))

    timeline: list["ShipmentEvent"] = Relationship(
        back_populates="shipment",
        cascade_delete=True,
        sa_relationship_kwargs={"lazy": "selectin", "order_by": "ShipmentEvent.created_at"},
    )

    seller_id: UUID = Field(foreign_key="seller.id")
    seller: "Seller" = Relationship(
        back_populates="shipments",
        sa_relationship_kwargs={"lazy": "selectin"},
    )

    delivery_partner_id: UUID = Field(foreign_key="delivery_partner.id")
    delivery_partner: "DeliveryPartner" = Relationship(
        back_populates="shipments",
        sa_relationship_kwargs={"lazy": "selectin"},
    )

    review: "Review" = Relationship(
        back_populates="shipment",
        cascade_delete=True,
        sa_relationship_kwargs={"lazy": "selectin", "uselist": False},
    )

    tags: list[Tag] = Relationship(
        back_populates="shipments",
        link_model=ShipmentTag,
        sa_relationship_kwargs={"lazy": "immediate"},
    )

    @property
    def status(self):
        return self.timeline[-1].status if self.timeline else None


class ShipmentEvent(SQLModel, table=True):
    __tablename__ = "shipment_event"  # pyright: ignore[reportAssignmentType]

    id: UUID = _id()
    created_at: datetime = _created_at()

    location: int
    status: ShipmentStatus
    description: str | None = Field(default=None)

    shipment_id: UUID = Field(foreign_key="shipment.id", ondelete="CASCADE")
    shipment: Shipment = Relationship(
        back_populates="timeline",
        sa_relationship_kwargs={"lazy": "selectin"},
    )


class User(SQLModel):
    name: str
    email: EmailStr = Field(unique=True)
    email_verified: bool = Field(default=False)
    password_hash: str = Field(exclude=True)


class Seller(User, table=True):
    __tablename__ = "seller"  # pyright: ignore[reportAssignmentType]

    id: UUID = _id()
    created_at: datetime = _created_at()

    address: str | None = Field(default=None)
    zip_code: int | None = Field(default=None)

    shipments: list[Shipment] = Relationship(
        back_populates="seller",
        sa_relationship_kwargs={"lazy": "selectin"},
    )


class DeliveryPartner(User, table=True):
    __tablename__ = "delivery_partner"  # pyright: ignore[reportAssignmentType]

    id: UUID = _id()
    created_at: datetime = _created_at()

    serviceable_zip_codes: list[int] = Field(sa_column=Column(ARRAY(INTEGER)))
    max_handling_capacity: int

    shipments: list[Shipment] = Relationship(
        back_populates="delivery_partner",
        sa_relationship_kwargs={"lazy": "selectin"},
    )

    @property
    def active_shipments(self):
        return [
            shipment
            for shipment in self.shipments
            if shipment.status not in (ShipmentStatus.delivered, ShipmentStatus.cancelled)
        ]

    @property
    def current_handling_capacity(self):
        return self.max_handling_capacity - len(self.active_shipments)


class Review(SQLModel, table=True):
    __tablename__ = "review"  # pyright: ignore[reportAssignmentType]
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="review_rating_check"),)

    id: UUID = _id()
    created_at: datetime = _created_at()

    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None)

    shipment_id: UUID = Field(foreign_key="shipment.id", ondelete="CASCADE", unique=True)
    shipment: Shipment = Relationship(
        back_populates="review",
        sa_relationship_kwargs={"lazy": "selectin"},
    )
