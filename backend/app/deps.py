"""
共享依赖与校验 helper

项目协作引入后，所有「项目内数据」的访问都统一走这里：
  - get_project_access  取项目 + 当前用户角色（无关系按 404 处理，不暴露项目是否存在）
  - require_project_role 在角色不足时抛 403
  - get_todo_access     待办 → 所属项目 → 角色
"""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Project, Todo
from app.permissions import ROLE_LABELS, ROLE_VIEWER, resolve_project_role, role_at_least


def get_project_access(db: Session, project_id: int, user_id: int) -> tuple[Project, str]:
    """校验项目存在且当前用户可访问，返回 (项目, 角色)"""
    project = db.get(Project, project_id)
    role = resolve_project_role(db, project, user_id) if project is not None else None
    if project is None or role is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    return project, role


def require_project_role(
    db: Session, project_id: int, user_id: int, minimum: str = ROLE_VIEWER
) -> tuple[Project, str]:
    """要求当前用户在项目中至少具备 minimum 角色，否则 403"""
    project, role = get_project_access(db, project_id, user_id)
    if not role_at_least(role, minimum):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"权限不足：该操作需要「{ROLE_LABELS[minimum]}」及以上权限",
        )
    return project, role


def get_project_for_user(db: Session, project_id: int, user_id: int) -> Project:
    """兼容旧调用：只校验可访问（任意角色），返回项目"""
    project, _ = get_project_access(db, project_id, user_id)
    return project


def get_todo_access(db: Session, todo_id: int, user_id: int) -> tuple[Todo, str]:
    """取待办所属项目并校验访问权限，返回 (待办, 角色)"""
    todo = db.get(Todo, todo_id)
    if todo is None or todo.project_id is None:
        raise HTTPException(status_code=404, detail="待办事项不存在")
    _, role = get_project_access(db, todo.project_id, user_id)
    return todo, role
