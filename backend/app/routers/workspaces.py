"""
工作区路由 - CRUD 操作与排序
要点:
  - 工作区归属于用户，数据隔离
  - 删除工作区会级联删除其下的项目（及项目的分组/待办）
  - 工作区支持拖拽排序
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import User, Workspace
from app.schemas import (
    WorkspaceCreate,
    WorkspaceReorder,
    WorkspaceResponse,
    WorkspaceUpdate,
)

router = APIRouter(prefix="/workspaces", tags=["工作区"])


def _get_workspace_or_404(db: Session, workspace_id: int, user_id: int) -> Workspace:
    workspace = (
        db.query(Workspace)
        .filter(Workspace.id == workspace_id, Workspace.owner_id == user_id)
        .first()
    )
    if not workspace:
        raise HTTPException(status_code=404, detail="工作区不存在")
    return workspace


@router.post("/", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
def create_workspace(
    workspace_in: WorkspaceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """创建一个工作区，自动追加到列表末尾"""
    max_order = (
        db.query(func.max(Workspace.sort_order))
        .filter(Workspace.owner_id == current_user.id)
        .scalar()
    )
    next_order = (max_order or 0) + 1
    workspace = Workspace(name=workspace_in.name, owner_id=current_user.id, sort_order=next_order)
    db.add(workspace)
    db.commit()
    db.refresh(workspace)
    return workspace


@router.get("/", response_model=list[WorkspaceResponse])
def list_workspaces(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取当前用户的全部工作区，按 sort_order 排序"""
    return (
        db.query(Workspace)
        .filter(Workspace.owner_id == current_user.id)
        .order_by(Workspace.sort_order.asc(), Workspace.created_at.desc())
        .all()
    )


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
def update_workspace(
    workspace_id: int,
    workspace_in: WorkspaceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """更新工作区（目前仅支持改名）"""
    workspace = _get_workspace_or_404(db, workspace_id, current_user.id)
    if workspace_in.name is not None:
        workspace.name = workspace_in.name
    db.commit()
    db.refresh(workspace)
    return workspace


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """删除工作区：级联删除其下项目（及分组、待办）"""
    workspace = _get_workspace_or_404(db, workspace_id, current_user.id)
    db.delete(workspace)
    db.commit()


@router.post("/reorder", response_model=list[WorkspaceResponse])
def reorder_workspaces(
    body: WorkspaceReorder,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """按给定 id 顺序批量重排当前用户的工作区（拖拽排序写回）"""
    ordered_ids = body.ordered_ids
    if len(ordered_ids) != len(set(ordered_ids)):
        raise HTTPException(status_code=400, detail="ordered_ids 不能包含重复 id")

    workspaces = (
        db.query(Workspace)
        .filter(Workspace.owner_id == current_user.id, Workspace.id.in_(ordered_ids))
        .all()
    )
    if len(workspaces) != len(ordered_ids):
        raise HTTPException(status_code=400, detail="存在不属于当前用户的工作区 id")

    ws_map = {w.id: w for w in workspaces}
    for index, workspace_id in enumerate(ordered_ids):
        ws_map[workspace_id].sort_order = index

    db.commit()

    return (
        db.query(Workspace)
        .filter(Workspace.owner_id == current_user.id)
        .order_by(Workspace.sort_order.asc(), Workspace.created_at.desc())
        .all()
    )
