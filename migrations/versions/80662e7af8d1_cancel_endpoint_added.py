"""cancel endpoint added

Revision ID: 80662e7af8d1
Revises: 97c163c49100
Create Date: 2026-12-22 09:50:19.277876

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision: str = '80662e7af8d1'
down_revision: Union[str, Sequence[str], None] = '97c163c49100'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
