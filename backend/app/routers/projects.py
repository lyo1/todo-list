"""
项目路由 - CRUD、排序与成员协作

要点:
  - 项目归属于工作区，工作区所有者天然是项目所有者
  - 项目可邀请其他用户加入协作，每人一个角色：
      viewer 只读 / editor 读写（可删自己的待办） / admin 管理员 / owner 所有者
  - 查看项目与成员：任意角色；编辑项目：admin+；删除项目：owner
  - 成员管理：admin+（管理员不能修改/移除管理员与所有者，也不能授予管理员）
  - 删除项目会级联删除其下的分组与待办
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.deps import get_project_access, require_project_role
from app.models import Project, ProjectMember, User, Workspace
from app.permissions import (
    ASSIGNABLE_ROLES,
    ROLE_ADMIN,
    ROLE_OWNER,
    ROLE_RANK,
)
from app.schemas import (
    ProjectCreate,
    ProjectMemberAdd,
    ProjectMemberResponse,
    ProjectMemberUpdate,
    ProjectReorder,
    ProjectResponse,
    ProjectTransfer,
    ProjectUpdate,
)

router = APIRouter(prefix="/projects", tags=["项目"])


# ---- 内部 helper ----

def _get_workspace_or_404(db: Session, workspace_id: int, user_id: int) -> Workspace:
    workspace = (
        db.query(Workspace)
        .filter(Workspace.id == workspace_id, Workspace.owner_id == user_id)
        .first()
    )
    if not workspace:
        raise HTTPException(status_code=404, detail="工作区不存在")
    return workspace


def _member_counts(db: Session, project_ids: list[int]) -> dict[int, int]:
    """批量统计项目成员数，避免列表接口 N+1 查询"""
    if not project_ids:
        return {}
    rows = (
        db.query(ProjectMember.project_id, func.count(ProjectMember.id))
        .filter(ProjectMember.project_id.in_(project_ids))
        .group_by(ProjectMember.project_id)
        .all()
    )
    return {project_id: count for project_id, count in rows}


def _roles_for(db: Session, project_ids: list[int], user_id: int) -> dict[int, str]:
    """批量取当前用户在这些项目中的角色（成员表），避免逐条查询"""
    if not project_ids:
        return {}
    rows = (
        db.query(ProjectMember.project_id, ProjectMember.role)
        .filter(
            ProjectMember.user_id == user_id,
            ProjectMember.project_id.in_(project_ids),
        )
        .all()
    )
    return {project_id: role for project_id, role in rows}


def _project_response(project: Project, role: str, member_count: int) -> ProjectResponse:
    return ProjectResponse.model_validate(project).model_copy(
        update={"role": role, "member_count": member_count}
    )


def _ensure_owner_membership(db: Session, project: Project) -> None:
    """兼容历史数据：所有者缺少成员记录时补一条"""
    if project.owner_id is None:
        return
    exists = (
        db.query(ProjectMember)
        .filter(
            ProjectMember.project_id == project.id,
            ProjectMember.user_id == project.owner_id,
        )
        .first()
    )
    if exists is None:
        db.add(
            ProjectMember(
                project_id=project.id, user_id=project.owner_id, role=ROLE_OWNER
            )
        )
        db.commit()


def _member_response(member: ProjectMember, owner_id: int | None) -> ProjectMemberResponse:
    return ProjectMemberResponse(
        user_id=member.user_id,
        username=member.user.username,
        email=member.user.email,
        role=member.role,
        joined_at=member.joined_at,
        is_owner=member.user_id == owner_id,
    )


def _list_members(db: Session, project: Project) -> list[ProjectMemberResponse]:
    _ensure_owner_membership(db, project)
    members = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project.id)
        .all()
    )
    members.sort(key=lambda m: (-ROLE_RANK.get(m.role, 0), m.joined_at))
    return [_member_response(m, project.owner_id) for m in members]


# ---- 项目 CRUD ----

@router.post("/", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    project_in: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """创建一个项目，创建者自动成为项目所有者，可同时邀请参与人员"""
    _get_workspace_or_404(db, project_in.workspace_id, current_user.id)

    # 先把「参与人员」解析成用户，避免项目建好了才发现某个用户不存在
    invitees: list[tuple[int, str]] = []
    seen: set[int] = {current_user.id}
    for member_in in project_in.members:
        if member_in.role not in ASSIGNABLE_ROLES:
            raise HTTPException(status_code=400, detail="成员角色只能是只读、读写或管理员")
        keyword = member_in.username.strip()
        target = (
            db.query(User)
            .filter(or_(User.username == keyword, User.email == keyword))
            .first()
        )
        if target is None:
            raise HTTPException(
                status_code=404, detail=f"未找到用户「{keyword}」，请确认用户名或邮箱"
            )
        if target.id in seen:
            raise HTTPException(
                status_code=400, detail=f"「{keyword}」重复添加，或就是你自己"
            )
        seen.add(target.id)
        invitees.append((target.id, member_in.role))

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
        owner_id=current_user.id,
    )
    db.add(project)
    db.flush()
    db.add(
        ProjectMember(project_id=project.id, user_id=current_user.id, role=ROLE_OWNER)
    )
    for user_id, role in invitees:
        db.add(ProjectMember(project_id=project.id, user_id=user_id, role=role))
    db.commit()
    db.refresh(project)
    return _project_response(project, ROLE_OWNER, 1 + len(invitees))


@router.get("/", response_model=list[ProjectResponse])
def list_projects(
    workspace_id: int = Query(description="所属工作区 id"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取自己工作区下的项目列表，按 sort_order 排序"""
    _get_workspace_or_404(db, workspace_id, current_user.id)
    projects = (
        db.query(Project)
        .filter(Project.workspace_id == workspace_id)
        .order_by(Project.sort_order.asc(), Project.created_at.desc())
        .all()
    )
    counts = _member_counts(db, [p.id for p in projects])
    roles = _roles_for(db, [p.id for p in projects], current_user.id)
    return [
        _project_response(
            p,
            ROLE_OWNER if p.owner_id == current_user.id else roles.get(p.id, ROLE_OWNER),
            counts.get(p.id, 1),
        )
        for p in projects
    ]


@router.get("/shared", response_model=list[ProjectResponse])
def list_shared_projects(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """别人邀请我协作的项目（我不是项目所属工作区的所有者）"""
    memberships = (
        db.query(ProjectMember)
        .filter(ProjectMember.user_id == current_user.id)
        .all()
    )
    if not memberships:
        return []
    role_map = {m.project_id: m.role for m in memberships}
    projects = (
        db.query(Project)
        .join(Workspace, Project.workspace_id == Workspace.id)
        .filter(
            Project.id.in_(list(role_map.keys())),
            Workspace.owner_id != current_user.id,
        )
        .order_by(Project.created_at.desc())
        .all()
    )
    counts = _member_counts(db, [p.id for p in projects])
    return [
        _project_response(p, role_map[p.id], counts.get(p.id, 0)) for p in projects
    ]


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """根据 ID 获取单个项目（项目成员均可查看）"""
    project, role = get_project_access(db, project_id, current_user.id)
    counts = _member_counts(db, [project.id])
    return _project_response(project, role, counts.get(project.id, 0))


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: int,
    project_in: ProjectUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """更新项目（名称/描述/封面），需要管理员及以上权限"""
    project, role = require_project_role(db, project_id, current_user.id, ROLE_ADMIN)
    data = project_in.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(project, field, value)
    db.commit()
    db.refresh(project)
    counts = _member_counts(db, [project.id])
    return _project_response(project, role, counts.get(project.id, 0))


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """删除项目：仅所有者可操作，级联删除其下分组与待办"""
    project, _ = require_project_role(db, project_id, current_user.id, ROLE_OWNER)
    db.delete(project)
    db.commit()


@router.post("/reorder", response_model=list[ProjectResponse])
def reorder_projects(
    body: ProjectReorder,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """项目拖拽排序 / 跨工作区移动（仅工作区所有者可操作）

    - 不传 workspace_id：在同一工作区内重排
    - 传 workspace_id：列表里的项目全部归入该工作区，并按列表顺序排好，
      前端拖拽项目到另一个工作区时就是靠这个参数一次完成「换归属 + 定位」
    """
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

    if body.workspace_id is not None:
        # 跨工作区拖拽：目标工作区必须也是当前用户的
        target = _get_workspace_or_404(db, body.workspace_id, current_user.id)
        workspace_id = target.id
    else:
        workspace_ids = {p.workspace_id for p in projects}
        if len(workspace_ids) != 1:
            raise HTTPException(status_code=400, detail="只能在同一工作区内重排项目")
        workspace_id = next(iter(workspace_ids))

    project_map = {p.id: p for p in projects}
    for index, project_id in enumerate(ordered_ids):
        project = project_map[project_id]
        project.workspace_id = workspace_id
        project.sort_order = index

    db.commit()

    ordered = (
        db.query(Project)
        .filter(Project.workspace_id == workspace_id)
        .order_by(Project.sort_order.asc(), Project.created_at.desc())
        .all()
    )
    counts = _member_counts(db, [p.id for p in ordered])
    roles = _roles_for(db, [p.id for p in ordered], current_user.id)
    return [
        _project_response(
            p,
            ROLE_OWNER if p.owner_id == current_user.id else roles.get(p.id, ROLE_OWNER),
            counts.get(p.id, 1),
        )
        for p in ordered
    ]


# ---- 项目成员（协作）----

@router.get("/{project_id}/members", response_model=list[ProjectMemberResponse])
def list_members(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """查看项目成员列表（任意角色均可查看）"""
    project, _ = get_project_access(db, project_id, current_user.id)
    return _list_members(db, project)


@router.post(
    "/{project_id}/members",
    response_model=ProjectMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_member(
    project_id: int,
    payload: ProjectMemberAdd,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """邀请成员：按用户名或邮箱匹配已注册用户，加入后立即生效"""
    project, role = require_project_role(db, project_id, current_user.id, ROLE_ADMIN)

    if payload.role not in ASSIGNABLE_ROLES:
        raise HTTPException(status_code=400, detail="只能邀请为只读、读写或管理员")
    if payload.role == ROLE_ADMIN and role != ROLE_OWNER:
        raise HTTPException(status_code=403, detail="只有所有者可以直接授予管理员权限")

    keyword = payload.username.strip()
    target = (
        db.query(User)
        .filter(or_(User.username == keyword, User.email == keyword))
        .first()
    )
    if target is None:
        raise HTTPException(status_code=404, detail="未找到该用户，请确认用户名或邮箱")
    if target.id == project.owner_id:
        raise HTTPException(status_code=400, detail="对方已是项目所有者")
    existing = (
        db.query(ProjectMember)
        .filter(
            ProjectMember.project_id == project.id,
            ProjectMember.user_id == target.id,
        )
        .first()
    )
    if existing is not None:
        raise HTTPException(status_code=400, detail="该用户已在项目中")

    member = ProjectMember(project_id=project.id, user_id=target.id, role=payload.role)
    db.add(member)
    db.commit()
    db.refresh(member)
    return _member_response(member, project.owner_id)


@router.patch("/{project_id}/members/{user_id}", response_model=ProjectMemberResponse)
def update_member_role(
    project_id: int,
    user_id: int,
    payload: ProjectMemberUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """调整成员角色：管理员可调整只读/读写，所有者可调整管理员"""
    project, role = require_project_role(db, project_id, current_user.id, ROLE_ADMIN)

    member = (
        db.query(ProjectMember)
        .filter(
            ProjectMember.project_id == project.id,
            ProjectMember.user_id == user_id,
        )
        .first()
    )
    if member is None:
        raise HTTPException(status_code=404, detail="该用户不是项目成员")
    if member.role == ROLE_OWNER or member.user_id == project.owner_id:
        raise HTTPException(status_code=400, detail="所有者角色只能通过转让获得")
    if role != ROLE_OWNER and member.role == ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="只有所有者可以调整管理员的权限")
    if payload.role == ROLE_ADMIN and role != ROLE_OWNER:
        raise HTTPException(status_code=403, detail="只有所有者可以直接授予管理员权限")

    member.role = payload.role
    db.commit()
    db.refresh(member)
    return _member_response(member, project.owner_id)


@router.delete(
    "/{project_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT
)
def remove_member(
    project_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """移除成员；成员也可以主动退出（所有者需先转让项目）"""
    project, role = get_project_access(db, project_id, current_user.id)

    member = (
        db.query(ProjectMember)
        .filter(
            ProjectMember.project_id == project.id,
            ProjectMember.user_id == user_id,
        )
        .first()
    )
    if member is None:
        raise HTTPException(status_code=404, detail="该用户不是项目成员")

    if user_id == current_user.id:
        # 主动退出
        if member.role == ROLE_OWNER or user_id == project.owner_id:
            raise HTTPException(status_code=400, detail="所有者需先转让项目才能退出")
    else:
        if role not in (ROLE_ADMIN, ROLE_OWNER):
            raise HTTPException(status_code=403, detail="权限不足：需要管理员及以上权限")
        if member.role == ROLE_OWNER or user_id == project.owner_id:
            raise HTTPException(status_code=400, detail="不能移除项目所有者")
        if member.role == ROLE_ADMIN and role != ROLE_OWNER:
            raise HTTPException(status_code=403, detail="只有所有者可以移除管理员")

    db.delete(member)
    db.commit()


@router.post(
    "/{project_id}/transfer", response_model=list[ProjectMemberResponse]
)
def transfer_ownership(
    project_id: int,
    payload: ProjectTransfer,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """转让项目所有权：原所有者降为管理员"""
    project, _ = require_project_role(db, project_id, current_user.id, ROLE_OWNER)

    if payload.user_id == current_user.id:
        raise HTTPException(status_code=400, detail="不能转让给自己")

    target = (
        db.query(ProjectMember)
        .filter(
            ProjectMember.project_id == project.id,
            ProjectMember.user_id == payload.user_id,
        )
        .first()
    )
    if target is None:
        raise HTTPException(status_code=400, detail="对方还不是项目成员，请先邀请")

    old_owner = (
        db.query(ProjectMember)
        .filter(
            ProjectMember.project_id == project.id,
            ProjectMember.user_id == current_user.id,
        )
        .first()
    )
    if old_owner is None:
        old_owner = ProjectMember(
            project_id=project.id, user_id=current_user.id, role=ROLE_ADMIN
        )
        db.add(old_owner)
    else:
        old_owner.role = ROLE_ADMIN

    target.role = ROLE_OWNER
    project.owner_id = target.user_id
    db.commit()
    db.refresh(project)
    return _list_members(db, project)
