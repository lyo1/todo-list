"""
Todo 路由 - CRUD 操作
教程要点:
  - 完整的 CRUD (创建/读取/更新/删除)
  - Query 参数实现分页和过滤
  - 依赖注入获取当前用户，实现数据隔离
  - HTTP 状态码的正确使用
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import Todo, User
from app.schemas import TodoCreate, TodoReorder, TodoResponse, TodoUpdate

router = APIRouter(prefix="/todos", tags=["待办事项"])


@router.post("/", response_model=TodoResponse, status_code=status.HTTP_201_CREATED)
def create_todo(
    todo_in: TodoCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """创建一条待办事项 - 自动追加到列表末尾"""
    max_order = (
        db.query(func.max(Todo.sort_order))
        .filter(Todo.owner_id == current_user.id)
        .scalar()
    )
    next_order = (max_order or 0) + 1
    todo = Todo(**todo_in.model_dump(), owner_id=current_user.id, sort_order=next_order)
    db.add(todo)
    db.commit()
    db.refresh(todo)
    return todo


@router.get("/", response_model=list[TodoResponse])
def list_todos(
    completed: bool | None = Query(default=None, description="按完成状态过滤"),
    priority: int | None = Query(default=None, ge=1, le=5, description="按优先级过滤"),
    skip: int = Query(default=0, ge=0, description="跳过条数"),
    limit: int = Query(default=20, ge=1, le=100, description="每页条数"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取当前用户的待办列表，支持过滤和分页"""
    query = db.query(Todo).filter(Todo.owner_id == current_user.id)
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
    """按给定 id 顺序批量重排当前用户的待办事项（拖拽排序写回）"""
    ordered_ids = body.ordered_ids
    if len(ordered_ids) != len(set(ordered_ids)):
        raise HTTPException(status_code=400, detail="ordered_ids 不能包含重复 id")

    todos = (
        db.query(Todo)
        .filter(Todo.owner_id == current_user.id, Todo.id.in_(ordered_ids))
        .all()
    )
    if len(todos) != len(ordered_ids):
        raise HTTPException(status_code=400, detail="存在不属于当前用户的待办 id")

    todo_map = {todo.id: todo for todo in todos}
    for index, todo_id in enumerate(ordered_ids):
        todo_map[todo_id].sort_order = index

    db.commit()

    return (
        db.query(Todo)
        .filter(Todo.owner_id == current_user.id)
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
    """更新待办事项（部分更新）"""
    todo = db.query(Todo).filter(Todo.id == todo_id, Todo.owner_id == current_user.id).first()
    if not todo:
        raise HTTPException(status_code=404, detail="待办事项不存在")

    for field, value in todo_in.model_dump(exclude_unset=True).items():
        setattr(todo, field, value)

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
