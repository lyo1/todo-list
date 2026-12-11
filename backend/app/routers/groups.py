"""
分组路由 - CRUD 操作与排序

要点:
  - 分组归属于项目（project 作用域），权限由项目角色决定：
      查看：任意角色；新建/改名/排序：editor+；删除：admin+
  - 删除分组时其下待办移入「未分组」（group_id 置空），不删除待办本身
  - 分组支持拖拽排序（项目内独立排序，所有协作者共享同一顺序）
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.deps import get_project_access, require_project_role
from app.models import Group, Todo, User
from app.permissions import ROLE_ADMIN, ROLE_EDITOR, ROLE_VIEWER
from app.schemas import GroupCreate, GroupReorder, GroupResponse, GroupUpdate

router = APIRouter(prefix="/groups", tags=["分组"])


def _get_group_with_role(
    db: Session, group_id: int, user_id: int, minimum: str = ROLE_VIEWER
) -> tuple[Group, str]:
    group = db.get(Group, group_id)
    if group is None or group.project_id is None:
        raise HTTPException(status_code=404, detail="分组不存在")
    _, role = require_project_role(db, group.project_id, user_id, minimum)
    return group, role


@router.post("/", response_model=GroupResponse, status_code=status.HTTP_201_CREATED)
def create_group(
    group_in: GroupCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """创建一个分组，自动追加到项目的分组列表末尾（editor 及以上）"""
    require_project_role(db, group_in.project_id, current_user.id, ROLE_EDITOR)
    max_order = (
        db.query(func.max(Group.sort_order))
        .filter(Group.project_id == group_in.project_id)
        .scalar()
    )
    next_order = (max_order or 0) + 1
    group = Group(
        name=group_in.name,
        owner_id=current_user.id,
        project_id=group_in.project_id,
        sort_order=next_order,
    )
    db.add(group)
    db.commit()
    db.refresh(group)
    return group


@router.get("/", response_model=list[GroupResponse])
def list_groups(
    project_id: int = Query(description="所属项目 id"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取指定项目下的全部分组，按 sort_order 排序（任意角色）"""
    get_project_access(db, project_id, current_user.id)
    return (
        db.query(Group)
        .filter(Group.project_id == project_id)
        .order_by(Group.sort_order.asc(), Group.created_at.desc())
        .all()
    )


@router.patch("/{group_id}", response_model=GroupResponse)
def update_group(
    group_id: int,
    group_in: GroupUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """更新分组（目前仅支持改名，editor 及以上）"""
    group, _ = _get_group_with_role(db, group_id, current_user.id, ROLE_EDITOR)
    if group_in.name is not None:
        group.name = group_in.name
    db.commit()
    db.refresh(group)
    return group


@router.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_group(
    group_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """删除分组：其下待办移入「未分组」，不删除待办本身（admin 及以上）"""
    group, _ = _get_group_with_role(db, group_id, current_user.id, ROLE_ADMIN)
    db.query(Todo).filter(Todo.group_id == group_id).update(
        {Todo.group_id: None}, synchronize_session=False
    )
    db.delete(group)
    db.commit()


@router.post("/reorder", response_model=list[GroupResponse])
def reorder_groups(
    body: GroupReorder,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """按给定 id 顺序批量重排指定项目下的分组（editor 及以上）"""
    require_project_role(db, body.project_id, current_user.id, ROLE_EDITOR)
    ordered_ids = body.ordered_ids
    if len(ordered_ids) != len(set(ordered_ids)):
        raise HTTPException(status_code=400, detail="ordered_ids 不能包含重复 id")

    groups = (
        db.query(Group)
        .filter(Group.project_id == body.project_id, Group.id.in_(ordered_ids))
        .all()
    )
    if len(groups) != len(ordered_ids):
        raise HTTPException(status_code=400, detail="存在不属于该项目的分组 id")

    group_map = {g.id: g for g in groups}
    for index, group_id in enumerate(ordered_ids):
        group_map[group_id].sort_order = index

    db.commit()

    return (
        db.query(Group)
        .filter(Group.project_id == body.project_id)
        .order_by(Group.sort_order.asc(), Group.created_at.desc())
        .all()
    )
