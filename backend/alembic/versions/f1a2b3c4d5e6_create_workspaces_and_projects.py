"""create workspaces and projects tables, add project_id to groups and todos

Revision ID: f1a2b3c4d5e6
Revises: c4d2e8f1a3b5
Create Date: 2026-12-10 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f1a2b3c4d5e6'
down_revision: Union[str, Sequence[str], None] = 'c4d2e8f1a3b5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # ---- workspaces ----
    op.create_table(
        'workspaces',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.Column('owner_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('workspaces', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_workspaces_id'), ['id'], unique=False)
        batch_op.create_index(batch_op.f('ix_workspaces_sort_order'), ['sort_order'], unique=False)

    # ---- projects ----
    op.create_table(
        'projects',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('projects', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_projects_id'), ['id'], unique=False)
        batch_op.create_index(batch_op.f('ix_projects_sort_order'), ['sort_order'], unique=False)

    # ---- groups / todos 增加 project_id（DB 层可空，应用层必填）----
    with op.batch_alter_table('groups', schema=None) as batch_op:
        batch_op.add_column(sa.Column('project_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_groups_project_id'), ['project_id'], unique=False)

    with op.batch_alter_table('todos', schema=None) as batch_op:
        batch_op.add_column(sa.Column('project_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_todos_project_id'), ['project_id'], unique=False)

    # ---- 回填：为每个已有用户建默认工作区 + 默认项目，并把其 groups/todos 挂上去 ----
    bind = op.get_bind()
    users = bind.execute(sa.text("SELECT id FROM users")).fetchall()
    for (user_id,) in users:
        bind.execute(
            sa.text(
                "INSERT INTO workspaces (name, sort_order, created_at, owner_id) "
                "VALUES ('默认工作区', 1, CURRENT_TIMESTAMP, :uid)"
            ),
            {"uid": user_id},
        )
        ws_id = bind.execute(sa.text("SELECT last_insert_rowid()")).scalar()
        bind.execute(
            sa.text(
                "INSERT INTO projects (name, sort_order, created_at, workspace_id) "
                "VALUES ('默认项目', 1, CURRENT_TIMESTAMP, :wid)"
            ),
            {"wid": ws_id},
        )
        proj_id = bind.execute(sa.text("SELECT last_insert_rowid()")).scalar()
        bind.execute(
            sa.text(
                "UPDATE groups SET project_id = :pid "
                "WHERE owner_id = :uid AND project_id IS NULL"
            ),
            {"pid": proj_id, "uid": user_id},
        )
        bind.execute(
            sa.text(
                "UPDATE todos SET project_id = :pid "
                "WHERE owner_id = :uid AND project_id IS NULL"
            ),
            {"pid": proj_id, "uid": user_id},
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('todos', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_todos_project_id'))
        batch_op.drop_column('project_id')

    with op.batch_alter_table('groups', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_groups_project_id'))
        batch_op.drop_column('project_id')

    with op.batch_alter_table('projects', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_projects_sort_order'))
        batch_op.drop_index(batch_op.f('ix_projects_id'))

    op.drop_table('projects')

    with op.batch_alter_table('workspaces', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_workspaces_sort_order'))
        batch_op.drop_index(batch_op.f('ix_workspaces_id'))

    op.drop_table('workspaces')
