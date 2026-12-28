"""create tag tables if missing and seed tags

Revision ID: b3f1c2a9d7e4
Revises: 008d875b2451
Create Date: 2026-12-27 16:10:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "b3f1c2a9d7e4"
down_revision: Union[str, Sequence[str], None] = "008d875b2451"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TAGS = {
    "EXPRESS": "Handle with priority",
    "STANDARD": "Regular delivery",
    "FRAGILE": "Handle with care",
    "HEAVY": "Weight exceeds 20kg",
    "INTERNATIONAL": "Package requires customs clearance",
    "DOMESTIC": "For delivery within the country",
    "TEMPERATURE_CONTROLLED": "Keep at controlled temperature",
    "GIFT": "Contains gift items",
    "RETURN": "Package is being returned",
    "DOCUMENTS": "Contains important documents",
}


def upgrade() -> None:
    """Upgrade schema."""
    inspector = sa.inspect(op.get_bind())

    if not inspector.has_table("tag"):
        op.create_table(
            "tag",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("name", sa.Enum(*TAGS, name="tagname"), nullable=False),
            sa.Column("instruction", sa.String(), nullable=False),
        )

    if not inspector.has_table("shipment_tag"):
        op.create_table(
            "shipment_tag",
            sa.Column(
                "shipment_id",
                sa.Uuid(),
                sa.ForeignKey("shipment.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column("tag_id", sa.Uuid(), sa.ForeignKey("tag.id"), primary_key=True),
        )

    for name, instruction in TAGS.items():
        op.execute(
            "INSERT INTO tag (id, name, instruction) "
            f"SELECT gen_random_uuid(), '{name}', '{instruction}' "
            f"WHERE NOT EXISTS (SELECT 1 FROM tag WHERE name = '{name}')"
        )


def downgrade() -> None:
    """Downgrade schema."""
    pass