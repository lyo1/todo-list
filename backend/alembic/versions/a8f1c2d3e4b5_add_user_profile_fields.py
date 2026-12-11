"""add user profile fields

Revision ID: a8f1c2d3e4b5
Revises: d7e8f9a0b1c2
Create Date: 2026-12-11 18:10:00.000000

给用户补充「昵称」和「头像」：
  - nickname 先以可空列加入，再把老数据回填为 username，应用层保证必填
  - avatar_url 存 /uploads/ 下的相对路径，NULL 表示用首字母兜底头像
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a8f1c2d3e4b5'
down_revision: Union[str, Sequence[str], None] = 'd7e8f9a0b1c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """新增昵称与头像字段，并把老用户的昵称回填为用户名。"""
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('nickname', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('avatar_url', sa.String(length=500), nullable=True))

    # 老用户没有昵称，用用户名顶上，保证「展示名」永远有值
    op.execute("UPDATE users SET nickname = username WHERE nickname IS NULL OR nickname = ''")


def downgrade() -> None:
    """移除昵称与头像字段。"""
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('avatar_url')
        batch_op.drop_column('nickname')
