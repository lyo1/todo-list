"""add default workspace flag

Revision ID: d7e8f9a0b1c2
Revises: c9d1e2f3a4b5
Create Date: 2026-12-11 13:00:00.000000

每个用户一个默认工作区：不可删除，删除其他工作区时项目迁入。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd7e8f9a0b1c2'
down_revision: Union[str, Sequence[str], None] = 'c9d1e2f3a4b5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('workspaces', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                'is_default',
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.create_index(
            batch_op.f('ix_workspaces_is_default'), ['is_default'], unique=False
        )

    # 老数据：把每个用户最早创建的工作区标记为默认（没有工作区的用户首次访问首页时自动创建）
    op.execute(
        """
        UPDATE workspaces
        SET is_default = TRUE
        WHERE id IN (
            SELECT id FROM (
                SELECT
                    id,
                    ROW_NUMBER() OVER (
                        PARTITION BY owner_id
                        ORDER BY sort_order ASC, created_at ASC, id ASC
                    ) AS rn
                FROM workspaces
            ) ranked
            WHERE rn = 1
        )
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('workspaces', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_workspaces_is_default'))
        batch_op.drop_column('is_default')
