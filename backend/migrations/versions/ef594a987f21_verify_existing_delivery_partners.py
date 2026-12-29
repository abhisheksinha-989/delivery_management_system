"""verify existing delivery_partners

Revision ID: ef594a987f21
Revises: eb61af4817ee
Create Date: 2026-12-25 11:11:08.496286

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision: str = 'ef594a987f21'
down_revision: Union[str, Sequence[str], None] = 'eb61af4817ee'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    for table in ("seller", "delivery_partner"):
        op.execute(
            f"UPDATE {table} SET email_verified = true "
            "WHERE created_at < '2026-12-24 09:08:27'"
        )


def downgrade() -> None:
    """Downgrade schema."""
    pass
