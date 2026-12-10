"""
Pydantic 模式 - 请求/响应数据验证
教程要点:
  - 用 BaseModel 定义请求体和响应体
  - 用 model_config 控制序列化行为
  - 区分创建模式(输入)和响应模式(输出)
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---- Todo 模式 ----

class TodoCreate(BaseModel):
    """创建 Todo 的请求体"""
    title: str = Field(min_length=1, max_length=200, examples=["买牛奶"])
    description: str | None = Field(default=None, max_length=500, examples=["去超市买两盒牛奶"])
    priority: int = Field(default=1, ge=1, le=5, description="优先级 1-5")


class TodoUpdate(BaseModel):
    """更新 Todo 的请求体 - 所有字段可选"""
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    completed: bool | None = None
    priority: int | None = Field(default=None, ge=1, le=5)


class TodoResponse(BaseModel):
    """Todo 响应模型"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    completed: bool
    priority: int
    sort_order: int
    created_at: datetime
    owner_id: int


class TodoReorder(BaseModel):
    """拖拽排序的请求体 - 按数组顺序重排"""
    ordered_ids: list[int] = Field(min_length=1, description="重排后的 todo id 列表，按先后顺序排列")


# ---- User 模式 ----

class UserCreate(BaseModel):
    """注册用户的请求体"""
    username: str = Field(min_length=3, max_length=50, examples=["zhangsan"])
    email: EmailStr = Field(examples=["zhangsan@example.com"])
    password: str = Field(min_length=6, max_length=100)


class UserResponse(BaseModel):
    """用户响应模型 - 不暴露密码"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    created_at: datetime


# ---- Auth 模式 ----

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
