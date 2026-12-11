"""
项目协作权限 - 角色定义与判定

四种角色，权限从低到高：
  viewer 只读        —— 只能查看项目、分组与待办
  editor 读写        —— 可新建/编辑待办与分组、拖拽排序；只能删除自己创建的待办
  admin  管理员      —— 可删除任意待办与分组、编辑项目信息、邀请/移除普通成员
  owner  所有者      —— 全部权限：删除项目、调整管理员、转让所有权

权限同时约束「项目级」操作和「内容级」操作，完整矩阵见 README。
"""

from sqlalchemy.orm import Session

from app.models import Project, ProjectMember, Workspace

ROLE_VIEWER = "viewer"
ROLE_EDITOR = "editor"
ROLE_ADMIN = "admin"
ROLE_OWNER = "owner"

# 由低到高的排序，用于「至少需要某角色」的判断
ROLE_RANK: dict[str, int] = {
    ROLE_VIEWER: 0,
    ROLE_EDITOR: 1,
    ROLE_ADMIN: 2,
    ROLE_OWNER: 3,
}

ROLE_LABELS: dict[str, str] = {
    ROLE_VIEWER: "只读",
    ROLE_EDITOR: "读写",
    ROLE_ADMIN: "管理员",
    ROLE_OWNER: "所有者",
}

# 可在成员管理里直接指派的角色（owner 只能通过转让获得）
ASSIGNABLE_ROLES = (ROLE_VIEWER, ROLE_EDITOR, ROLE_ADMIN)


def role_at_least(role: str | None, minimum: str) -> bool:
    """role 是否达到 minimum 要求的等级"""
    if role is None:
        return False
    return ROLE_RANK.get(role, -1) >= ROLE_RANK[minimum]


def can_view(role: str | None) -> bool:
    return role_at_least(role, ROLE_VIEWER)


def can_edit(role: str | None) -> bool:
    """能否新建/编辑内容（editor 及以上）"""
    return role_at_least(role, ROLE_EDITOR)


def can_manage(role: str | None) -> bool:
    """能否管理项目成员、删除他人内容（admin 及以上）"""
    return role_at_least(role, ROLE_ADMIN)


def can_delete_todo(role: str | None, todo_owner_id: int, user_id: int) -> bool:
    """editor 只能删自己创建的待办；admin 及以上可删任意待办"""
    if can_manage(role):
        return True
    return role == ROLE_EDITOR and todo_owner_id == user_id


def resolve_project_role(db: Session, project: Project, user_id: int) -> str | None:
    """计算用户在某项目中的角色；无任何关系时返回 None

    优先级：项目所有者 → 成员表 → 工作区所有者兜底（兼容历史数据）
    """
    if project.owner_id == user_id:
        return ROLE_OWNER
    membership = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project.id, ProjectMember.user_id == user_id)
        .first()
    )
    if membership is not None:
        return membership.role
    workspace = db.get(Workspace, project.workspace_id) if project.workspace_id else None
    if workspace is not None and workspace.owner_id == user_id:
        return ROLE_OWNER
    return None
