"""
项目路由 - CRUD 操作与排序
要点:
  - 项目归属于工作区，通过工作区校验归属当前用户
  - 删除项目会级联删除其下的分组与待办
  - 项目支持拖拽排序（工作区内独立排序）
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import Project, User, Workspace
from app.schemas import (
    ProjectCreate,
    ProjectReorder,
    ProjectResponse,
    ProjectUpdate,
)

router = APIRouter(prefix="/projects", tags=["项目"])


def _get_workspace_or_404(db: Session, workspace_id: int, user_id: int) -> Workspace:
    workspace = (
        db.query(Workspace)
        .filter(Workspace.id == workspace_id, Workspace.owner_id == user_id)
        .first()
    )
    if not workspace:
        raise HTTPException(status_code=404, detail="工作区不存在")
    return workspace


def _get_project_or_404(db: Session, project_id: int, user_id: int) -> Project:
    project = (
        db.query(Project)
        .join(Workspace, Project.workspace_id == Workspace.id)
        .filter(Project.id == project_id, Workspace.owner_id == user_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    return project


@router.post("/", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    project_in: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """创建一个项目，自动追加到所属工作区的项目列表末尾"""
    _get_workspace_or_404(db, project_in.workspace_id, current_user.id)
    max_order = (
        db.query(func.max(Project.sort_order))
        .filter(Project.workspace_id == project_in.workspace_id)
        .scalar()
    )
    next_order = (max_order or 0) + 1
    project = Project(
        name=project_in.name,
        workspace_id=project_in.workspace_id,
        sort_order=next_order,
        description=project_in.description,
        cover=project_in.cover,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.get("/", response_model=list[ProjectResponse])
def list_projects(
    workspace_id: int = Query(description="所属工作区 id"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取指定工作区下的项目列表，按 sort_order 排序"""
    _get_workspace_or_404(db, workspace_id, current_user.id)
    return (
        db.query(Project)
        .filter(Project.workspace_id == workspace_id)
        .order_by(Project.sort_order.asc(), Project.created_at.desc())
        .all()
    )


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """根据 ID 获取单个项目"""
    return _get_project_or_404(db, project_id, current_user.id)


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: int,
    project_in: ProjectUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """更新项目（名称/描述/封面）"""
    project = _get_project_or_404(db, project_id, current_user.id)
    data = project_in.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(project, field, value)
    db.commit()
    db.refresh(project)
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """删除项目：级联删除其下分组与待办"""
    project = _get_project_or_404(db, project_id, current_user.id)
    db.delete(project)
    db.commit()


@router.post("/reorder", response_model=list[ProjectResponse])
def reorder_projects(
    body: ProjectReorder,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """按给定 id 顺序批量重排项目（同一工作区内）"""
    ordered_ids = body.ordered_ids
    if len(ordered_ids) != len(set(ordered_ids)):
        raise HTTPException(status_code=400, detail="ordered_ids 不能包含重复 id")

    projects = (
        db.query(Project)
        .join(Workspace, Project.workspace_id == Workspace.id)
        .filter(Workspace.owner_id == current_user.id, Project.id.in_(ordered_ids))
        .all()
    )
    if len(projects) != len(ordered_ids):
        raise HTTPException(status_code=400, detail="存在不属于当前用户的项目 id")

    # 校验所有项目属于同一工作区
    workspace_ids = {p.workspace_id for p in projects}
    if len(workspace_ids) != 1:
        raise HTTPException(status_code=400, detail="只能在同一工作区内重排项目")
    workspace_id = next(iter(workspace_ids))

    project_map = {p.id: p for p in projects}
    for index, project_id in enumerate(ordered_ids):
        project_map[project_id].sort_order = index

    db.commit()

    return (
        db.query(Project)
        .filter(Project.workspace_id == workspace_id)
        .order_by(Project.sort_order.asc(), Project.created_at.desc())
        .all()
    )
