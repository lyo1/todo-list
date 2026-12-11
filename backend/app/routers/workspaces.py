"""
工作区路由 - CRUD 操作与排序
要点:
  - 工作区归属于用户，数据隔离
  - 每个用户有一个默认工作区（is_default=True）：不可删除，但可以拖拽排序
  - 删除普通工作区不再丢数据：其下项目会自动迁移到默认工作区
  - 工作区支持拖拽排序（默认工作区同样可以移动位置）
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import Project, User, Workspace
from app.schemas import (
    WorkspaceCreate,
    WorkspaceReorder,
    WorkspaceResponse,
    WorkspaceUpdate,
)

router = APIRouter(prefix="/workspaces", tags=["工作区"])

# 自动创建的默认工作区名称
DEFAULT_WORKSPACE_NAME = "默认工作区"


def _get_workspace_or_404(db: Session, workspace_id: int, user_id: int) -> Workspace:
    workspace = (
        db.query(Workspace)
        .filter(Workspace.id == workspace_id, Workspace.owner_id == user_id)
        .first()
    )
    if not workspace:
        raise HTTPException(status_code=404, detail="工作区不存在")
    return workspace


def ensure_default_workspace(db: Session, user_id: int) -> Workspace:
    """取当前用户的默认工作区，没有就补一个

    - 已经有 is_default 的工作区：直接返回
    - 老数据（迁移前创建的工作区都没有标记）：把最早创建的那个升级为默认，避免历史项目失去归属
    - 一个工作区都没有：新建「默认工作区」
    """
    workspace = (
        db.query(Workspace)
        .filter(Workspace.owner_id == user_id, Workspace.is_default.is_(True))
        .first()
    )
    if workspace:
        return workspace

    oldest = (
        db.query(Workspace)
        .filter(Workspace.owner_id == user_id)
        .order_by(Workspace.sort_order.asc(), Workspace.created_at.asc(), Workspace.id.asc())
        .first()
    )
    if oldest:
        oldest.is_default = True
        db.commit()
        db.refresh(oldest)
        return oldest

    max_order = (
        db.query(func.max(Workspace.sort_order))
        .filter(Workspace.owner_id == user_id)
        .scalar()
    )
    workspace = Workspace(
        name=DEFAULT_WORKSPACE_NAME,
        owner_id=user_id,
        sort_order=(max_order or 0) + 1,
        is_default=True,
    )
    db.add(workspace)
    db.commit()
    db.refresh(workspace)
    return workspace


def _ordered_workspaces(db: Session, user_id: int) -> list[Workspace]:
    return (
        db.query(Workspace)
        .filter(Workspace.owner_id == user_id)
        .order_by(Workspace.sort_order.asc(), Workspace.created_at.desc())
        .all()
    )


@router.post("/", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
def create_workspace(
    workspace_in: WorkspaceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """创建一个工作区，自动追加到列表末尾（新建的工作区不是默认工作区）"""
    max_order = (
        db.query(func.max(Workspace.sort_order))
        .filter(Workspace.owner_id == current_user.id)
        .scalar()
    )
    next_order = (max_order or 0) + 1
    workspace = Workspace(
        name=workspace_in.name,
        owner_id=current_user.id,
        sort_order=next_order,
        is_default=False,
    )
    db.add(workspace)
    db.commit()
    db.refresh(workspace)
    return workspace


@router.get("/", response_model=list[WorkspaceResponse])
def list_workspaces(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取当前用户的全部工作区，按 sort_order 排序

    首页首次打开时会自动补齐默认工作区，所以返回结果里一定有一个 is_default 的工作区。
    """
    ensure_default_workspace(db, current_user.id)
    return _ordered_workspaces(db, current_user.id)


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
def update_workspace(
    workspace_id: int,
    workspace_in: WorkspaceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """更新工作区（目前仅支持改名）；默认工作区不可编辑"""
    workspace = _get_workspace_or_404(db, workspace_id, current_user.id)
    if workspace.is_default:
        raise HTTPException(status_code=400, detail="默认工作区不可重命名")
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
    """删除工作区

    - 默认工作区不可删除，返回 400
    - 其他工作区删除时，其下项目（含分组、待办）不会被删除，而是整体迁移到默认工作区末尾
    """
    workspace = _get_workspace_or_404(db, workspace_id, current_user.id)
    if workspace.is_default:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="默认工作区不可删除",
        )

    default_workspace = ensure_default_workspace(db, current_user.id)

    projects = (
        db.query(Project)
        .filter(Project.workspace_id == workspace.id)
        .order_by(Project.sort_order.asc(), Project.id.asc())
        .all()
    )
    if projects:
        max_order = (
            db.query(func.max(Project.sort_order))
            .filter(Project.workspace_id == default_workspace.id)
            .scalar()
        )
        base_order = 0 if max_order is None else max_order + 1
        for offset, project in enumerate(projects):
            project.workspace_id = default_workspace.id
            project.sort_order = base_order + offset
        # 先落库把项目迁走，再删工作区，避免 ORM 级联把项目一起删掉
        db.flush()

    db.delete(workspace)
    db.commit()


@router.post("/reorder", response_model=list[WorkspaceResponse])
def reorder_workspaces(
    body: WorkspaceReorder,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """按给定 id 顺序批量重排当前用户的工作区（拖拽排序写回）

    默认工作区也参与排序，不限制它的位置。
    """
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

    return _ordered_workspaces(db, current_user.id)
