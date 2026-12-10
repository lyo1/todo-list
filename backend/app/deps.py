"""
共享依赖与校验 helper
"""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Project, Workspace


def get_project_for_user(db: Session, project_id: int, user_id: int) -> Project:
    """校验 project 存在且属于当前用户（通过 workspace → owner 关联），否则 404"""
    project = (
        db.query(Project)
        .join(Workspace, Project.workspace_id == Workspace.id)
        .filter(Project.id == project_id, Workspace.owner_id == user_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    return project
