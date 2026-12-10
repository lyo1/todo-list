"""add color to todos

Revision ID: d6e7f8a9b0c1
Revises: a2b3c4d5e6f7
Create Date: 2026-12-10 21:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd6e7f8a9b0c1'
down_revision: Union[str, Sequence[str], None] = 'a2b3c4d5e6f7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """为待办表增加卡片颜色字段（十六进制，可空）。"""
    with op.batch_alter_table('todos', schema=None) as batch_op:
        batch_op.add_column(sa.Column('color', sa.String(length=20), nullable=True))


def downgrade() -> None:
    """移除卡片颜色字段。"""
    with op.batch_alter_table('todos', schema=None) as batch_op:
        batch_op.drop_column('color')
