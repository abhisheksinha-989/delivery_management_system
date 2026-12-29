"""timezone columns and unique constraints

Revision ID: c4a1e7f9b210
Revises: b3f1c2a9d7e4
Create Date: 2026-12-29 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "c4a1e7f9b210"
down_revision: Union[str, Sequence[str], None] = "b3f1c2a9d7e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    inspector = sa.inspect(op.get_bind())

    for table in ("seller", "delivery_partner", "shipment", "shipment_event", "review"):
        columns = {c["name"]: c for c in inspector.get_columns(table)}
        if not getattr(columns["created_at"]["type"], "timezone", False):
            op.alter_column(
                table,
                "created_at",
                type_=sa.DateTime(timezone=True),
                postgresql_using="created_at AT TIME ZONE 'UTC'",
            )

    # fails if duplicate accounts already exist: clean them up first
    for table in ("seller", "delivery_partner"):
        op.execute(
            f"CREATE UNIQUE INDEX IF NOT EXISTS uq_{table}_email ON {table} (lower(email))"
        )

    # keeps one (the oldest) review per shipment
    op.execute(
        "DELETE FROM review a USING review b "
        "WHERE a.shipment_id = b.shipment_id AND (a.created_at, a.id) > (b.created_at, b.id)"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_review_shipment ON review (shipment_id)"
    )


def downgrade() -> None:
    """Downgrade schema."""
    for name in ("uq_review_shipment", "uq_seller_email", "uq_delivery_partner_email"):
        op.execute(f"DROP INDEX IF EXISTS {name}")