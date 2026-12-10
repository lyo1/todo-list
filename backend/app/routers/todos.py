"""
Todo 路由 - CRUD 操作
教程要点:
  - 完整的 CRUD (创建/读取/更新/删除)
  - Query 参数实现分页和过滤
  - 依赖注入获取当前用户，实现数据隔离
  - HTTP 状态码的正确使用

作用域: 待办归属于项目（project 作用域），通过项目校验归属当前用户
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.deps import get_project_for_user
from app.models import Group, Todo, User
from app.schemas import TodoCreate, TodoReorder, TodoResponse, TodoUpdate

router = APIRouter(prefix="/todos", tags=["待办事项"])


@router.post("/", response_model=TodoResponse, status_code=status.HTTP_201_CREATED)
def create_todo(
    todo_in: TodoCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """创建一条待办事项 - 自动追加到目标分组末尾"""
    get_project_for_user(db, todo_in.project_id, current_user.id)
    group_id = todo_in.group_id
    if group_id is not None:
        group = (
            db.query(Group)
            .filter(
                Group.id == group_id,
                Group.project_id == todo_in.project_id,
                Group.owner_id == current_user.id,
            )
            .first()
        )
        if not group:
            raise HTTPException(status_code=400, detail="分组不存在或不属于该项目")

    order_query = db.query(func.max(Todo.sort_order)).filter(Todo.project_id == todo_in.project_id)
    if group_id is None:
        order_query = order_query.filter(Todo.group_id.is_(None))
    else:
        order_query = order_query.filter(Todo.group_id == group_id)
    max_order = order_query.scalar()
    next_order = (max_order or 0) + 1

    todo = Todo(**todo_in.model_dump(), owner_id=current_user.id, sort_order=next_order)
    db.add(todo)
    db.commit()
    db.refresh(todo)
    return todo


@router.get("/", response_model=list[TodoResponse])
def list_todos(
    project_id: int = Query(description="所属项目 id"),
    completed: bool | None = Query(default=None, description="按完成状态过滤"),
    priority: int | None = Query(default=None, ge=1, le=5, description="按优先级过滤"),
    skip: int = Query(default=0, ge=0, description="跳过条数"),
    limit: int = Query(default=20, ge=1, le=100, description="每页条数"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取指定项目下的待办列表，支持过滤和分页"""
    get_project_for_user(db, project_id, current_user.id)
    query = db.query(Todo).filter(Todo.project_id == project_id)
    if completed is not None:
        query = query.filter(Todo.completed == completed)
    if priority is not None:
        query = query.filter(Todo.priority == priority)
    return (
        query.order_by(Todo.sort_order.asc(), Todo.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.post("/reorder", response_model=list[TodoResponse])
def reorder_todos(
    body: TodoReorder,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """在指定项目的指定分组内按给定 id 顺序重排待办（分组内拖拽排序写回）"""
    get_project_for_user(db, body.project_id, current_user.id)
    ordered_ids = body.ordered_ids
    group_id = body.group_id
    if len(ordered_ids) != len(set(ordered_ids)):
        raise HTTPException(status_code=400, detail="ordered_ids 不能包含重复 id")

    todos = (
        db.query(Todo)
        .filter(Todo.project_id == body.project_id, Todo.id.in_(ordered_ids))
        .all()
    )
    if len(todos) != len(ordered_ids):
        raise HTTPException(status_code=400, detail="存在不属于该项目的待办 id")
    for todo in todos:
        if todo.group_id != group_id:
            raise HTTPException(status_code=400, detail="待办事项不属于目标分组")

    todo_map = {todo.id: todo for todo in todos}
    for index, todo_id in enumerate(ordered_ids):
        todo_map[todo_id].sort_order = index

    db.commit()

    return (
        db.query(Todo)
        .filter(Todo.project_id == body.project_id)
        .order_by(Todo.sort_order.asc(), Todo.created_at.desc())
        .all()
    )


@router.get("/{todo_id}", response_model=TodoResponse)
def get_todo(
    todo_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """根据 ID 获取单条待办"""
    todo = db.query(Todo).filter(Todo.id == todo_id, Todo.owner_id == current_user.id).first()
    if not todo:
        raise HTTPException(status_code=404, detail="待办事项不存在")
    return todo


@router.patch("/{todo_id}", response_model=TodoResponse)
def update_todo(
    todo_id: int,
    todo_in: TodoUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """更新待办事项（部分更新）；变更 group_id 时会移到目标分组末尾"""
    todo = db.query(Todo).filter(Todo.id == todo_id, Todo.owner_id == current_user.id).first()
    if not todo:
        raise HTTPException(status_code=404, detail="待办事项不存在")

    data = todo_in.model_dump(exclude_unset=True)

    if data.get("group_id") is not None:
        group = (
            db.query(Group)
            .filter(
                Group.id == data["group_id"],
                Group.project_id == todo.project_id,
                Group.owner_id == current_user.id,
            )
            .first()
        )
        if not group:
            raise HTTPException(status_code=400, detail="分组不存在或不属于该项目")

    max_order = None
    if "group_id" in data:
        # 目标分组（排除自身）的最大 sort_order，用于把移动后的待办放到末尾
        new_group_id = data["group_id"]
        tail_query = db.query(func.max(Todo.sort_order)).filter(
            Todo.project_id == todo.project_id, Todo.id != todo.id
        )
        if new_group_id is None:
            tail_query = tail_query.filter(Todo.group_id.is_(None))
        else:
            tail_query = tail_query.filter(Todo.group_id == new_group_id)
        max_order = tail_query.scalar()

    for field, value in data.items():
        setattr(todo, field, value)

    if "group_id" in data:
        todo.sort_order = (max_order or 0) + 1

    db.commit()
    db.refresh(todo)
    return todo


@router.delete("/{todo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_todo(
    todo_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """删除一条待办事项"""
    todo = db.query(Todo).filter(Todo.id == todo_id, Todo.owner_id == current_user.id).first()
    if not todo:
        raise HTTPException(status_code=404, detail="待办事项不存在")
    db.delete(todo)
    db.commit()
