"""
数据模型 - SQLAlchemy ORM 模型
教程要点: 使用 Mapped 类型注解定义模型，建立表关系

层级: User → Workspace → Project → (Group →) Todo
默认工作区: Workspace.is_default 为 True 的那一个，不可删除，删除其他工作区时项目迁入
协作: Project ↔ ProjectMember ↔ User（成员角色：viewer / editor / admin / owner）
"""

from datetime import datetime

from sqlalchemy import ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(200))
    # 昵称：注册必填（界面层），老数据由迁移回填为 username；允许重复
    nickname: Mapped[str | None] = mapped_column(String(50), default=None, nullable=True)
    # 头像：/uploads/ 下的相对路径；NULL 表示使用昵称首字母兜底头像
    avatar_url: Mapped[str | None] = mapped_column(String(500), default=None, nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    workspaces: Mapped[list["Workspace"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )
    groups: Mapped[list["Group"]] = relationship(back_populates="owner", cascade="all, delete-orphan")
    todos: Mapped[list["Todo"]] = relationship(back_populates="owner", cascade="all, delete-orphan")
    project_memberships: Mapped[list["ProjectMember"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    sort_order: Mapped[int] = mapped_column(default=0, index=True)
    # 是否默认工作区：每个用户有且仅有一个，不可删除，但可以拖拽排序
    is_default: Mapped[bool] = mapped_column(default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    owner: Mapped["User"] = relationship(back_populates="workspaces")
    projects: Mapped[list["Project"]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(String(500), default=None, nullable=True)
    cover: Mapped[str | None] = mapped_column(String(500), default=None, nullable=True)
    sort_order: Mapped[int] = mapped_column(default=0, index=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"))
    # 项目所有者（创建者，可转让）；DB 层可空以兼容迁移前的老数据，应用层始终写入
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), default=None, nullable=True, index=True
    )

    workspace: Mapped["Workspace"] = relationship(back_populates="projects")
    owner: Mapped["User | None"] = relationship(foreign_keys=[owner_id])
    members: Mapped[list["ProjectMember"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    groups: Mapped[list["Group"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    todos: Mapped[list["Todo"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class ProjectMember(Base):
    """项目成员与角色

    owner 角色在同一项目内唯一，且与 projects.owner_id 保持一致；
    role 取值：viewer / editor / admin / owner
    """

    __tablename__ = "project_members"
    __table_args__ = (
        UniqueConstraint("project_id", "user_id", name="uq_project_members_project_user"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(20), default="editor")
    joined_at: Mapped[datetime] = mapped_column(server_default=func.now())

    project: Mapped["Project"] = relationship(back_populates="members")
    user: Mapped["User"] = relationship(back_populates="project_memberships")


class Group(Base):
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    sort_order: Mapped[int] = mapped_column(default=0, index=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    # 所属项目；DB 层可空（迁移回填兼容老数据），应用层必填
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id"), default=None, nullable=True, index=True
    )

    owner: Mapped["User"] = relationship(back_populates="groups")
    project: Mapped["Project | None"] = relationship(back_populates="groups")
    todos: Mapped[list["Todo"]] = relationship(back_populates="group")


class Todo(Base):
    __tablename__ = "todos"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(String(500), default=None)
    completed: Mapped[bool] = mapped_column(default=False)
    priority: Mapped[int] = mapped_column(default=1)
    # 卡片自定义颜色（十六进制，如 #60A5FA）；NULL 表示默认样式
    color: Mapped[str | None] = mapped_column(String(20), default=None, nullable=True)
    sort_order: Mapped[int] = mapped_column(default=0, index=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # 创建者；editor 只能删除自己创建的待办
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    # 所属分组，NULL 表示「未分组」
    group_id: Mapped[int | None] = mapped_column(ForeignKey("groups.id"), default=None, nullable=True, index=True)
    # 所属项目；DB 层可空（迁移回填兼容老数据），应用层必填
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id"), default=None, nullable=True, index=True
    )

    owner: Mapped["User"] = relationship(back_populates="todos")
    project: Mapped["Project | None"] = relationship(back_populates="todos")
    group: Mapped["Group | None"] = relationship(back_populates="todos")


class PasswordResetToken(Base):
    """找回密码的一次性令牌

    只存令牌的 SHA-256 摘要，明文令牌仅出现在邮件链接里；
    使用后写入 used_at，超过 expires_at 即失效。
    """

    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column()
    used_at: Mapped[datetime | None] = mapped_column(default=None, nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    user: Mapped["User"] = relationship()
