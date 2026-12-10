"""add sort_order to todos

Revision ID: b7c3f0a1e9d2
Revises: 1814417ae7f9
Create Date: 2026-12-10 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7c3f0a1e9d2'
down_revision: Union[str, Sequence[str], None] = '1814417ae7f9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('todos', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0')
        )
        batch_op.create_index(
            batch_op.f('ix_todos_sort_order'), ['sort_order'], unique=False
        )

    # 回填初始顺序：按 created_at 倒序（新建在前）分配递增 sort_order，
    # 使已有数据在切换到 sort_order 排序后展示顺序保持不变。
    op.execute(
        "UPDATE todos SET sort_order = ("
        "SELECT COUNT(*) FROM todos AS t2 "
        "WHERE t2.created_at > todos.created_at "
        "OR (t2.created_at = todos.created_at AND t2.id > todos.id)"
        ")"
    )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('todos', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_todos_sort_order'))
        batch_op.drop_column('sort_order')
