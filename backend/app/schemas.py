"""
Pydantic 模式 - 请求/响应数据验证
教程要点:
  - 用 BaseModel 定义请求体和响应体
  - 用 model_config 控制序列化行为
  - 区分创建模式(输入)和响应模式(输出)

层级: Workspace → Project → (Group →) Todo
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---- Workspace 模式 ----

class WorkspaceCreate(BaseModel):
    """创建工作区的请求体"""
    name: str = Field(min_length=1, max_length=100, examples=["我的工作区"])


class WorkspaceUpdate(BaseModel):
    """更新工作区的请求体"""
    name: str | None = Field(default=None, min_length=1, max_length=100)


class WorkspaceResponse(BaseModel):
    """工作区响应模型"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    sort_order: int
    # 默认工作区标记：不可删除，删除其他工作区时其项目迁入这里
    is_default: bool = False
    created_at: datetime
    owner_id: int


class WorkspaceReorder(BaseModel):
    """工作区拖拽排序的请求体"""
    ordered_ids: list[int] = Field(min_length=1, description="重排后的工作区 id 列表，按先后顺序排列")


# ---- Project 模式 ----

class ProjectMemberInvite(BaseModel):
    """创建项目时一并邀请的成员（按用户名或注册邮箱匹配已有用户）"""
    username: str = Field(min_length=1, max_length=100, description="对方用户名或注册邮箱")
    role: str = Field(
        default="editor",
        pattern=r"^(viewer|editor|admin)$",
        description="成员角色：viewer 只读 / editor 读写 / admin 管理员",
    )


class ProjectCreate(BaseModel):
    """创建项目的请求体"""
    name: str = Field(min_length=1, max_length=100, examples=["官网改版"])
    workspace_id: int = Field(description="所属工作区 id")
    description: str | None = Field(default=None, max_length=500, description="项目描述")
    cover: str | None = Field(default=None, max_length=500, description="项目封面路径，如 /uploads/xxx.jpg")
    members: list[ProjectMemberInvite] = Field(
        default_factory=list,
        description="创建时直接邀请的成员；一次建好项目并把参与人员加进去",
    )


class ProjectUpdate(BaseModel):
    """更新项目的请求体"""
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    cover: str | None = Field(default=None, max_length=500)


class MemberBrief(BaseModel):
    """成员精简信息：用于右上角头像堆叠、项目卡头像预览，避免带邮箱等隐私字段"""
    user_id: int
    username: str
    nickname: str | None = None
    avatar_url: str | None = None
    role: str
    is_owner: bool = False


class ProjectResponse(BaseModel):
    """项目响应模型

    role / member_count 由接口按当前登录用户计算后填充，便于前端直接做权限控制。
    """
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    cover: str | None
    sort_order: int
    created_at: datetime
    workspace_id: int
    owner_id: int | None = None
    # 当前用户在该项目中的角色：viewer / editor / admin / owner
    role: str | None = None
    member_count: int = 0
    # 项目卡上的头像预览（最多 4 个，按角色排序）
    member_preview: list[MemberBrief] = Field(default_factory=list)
    # 任务总数 / 未完成数，列表页批量聚合，避免前端逐个项目统计
    todo_total: int = 0
    todo_pending: int = 0


class ProjectReorder(BaseModel):
    """项目拖拽排序的请求体

    - 只传 ordered_ids：在项目当前所在的工作区内重排
    - 同时传 workspace_id：把这个列表里的项目移动到该工作区（跨工作区拖拽），并按列表顺序排好
    """
    ordered_ids: list[int] = Field(min_length=1, description="重排后的项目 id 列表，按先后顺序排列")
    workspace_id: int | None = Field(
        default=None,
        description="目标工作区 id；传入表示把列表中的项目移动到该工作区（拖拽改变归属）",
    )


# ---- 项目成员（协作）模式 ----

class ProjectMemberAdd(BaseModel):
    """邀请成员：按用户名或邮箱查找已有用户，直接加入项目"""
    username: str = Field(
        min_length=1, max_length=100, description="对方用户名或注册邮箱", examples=["zhangsan"]
    )
    role: str = Field(
        default="editor",
        pattern=r"^(viewer|editor|admin)$",
        description="初始角色：viewer 只读 / editor 读写 / admin 管理员（所有者只能通过转让获得）",
    )


class ProjectMemberUpdate(BaseModel):
    """调整成员角色"""
    role: str = Field(
        pattern=r"^(viewer|editor|admin)$",
        description="新角色：viewer / editor / admin",
    )


class ProjectMemberResponse(BaseModel):
    """项目成员响应模型"""
    user_id: int
    username: str
    nickname: str | None = None
    avatar_url: str | None = None
    email: str
    role: str
    joined_at: datetime
    is_owner: bool = False


class GroupTaskStats(BaseModel):
    """单个分组的任务统计；group_id 为 None 表示「未分组」"""
    group_id: int | None
    total: int = 0
    pending: int = 0


class ProjectStats(BaseModel):
    """项目任务统计，不受列表筛选与分页影响"""
    total: int = 0
    pending: int = 0
    completed: int = 0
    groups: list[GroupTaskStats] = Field(default_factory=list)


class ProjectTransfer(BaseModel):
    """转让项目所有权"""
    user_id: int = Field(description="接收所有权的成员 user_id")


# ---- Group 模式 ----

class GroupCreate(BaseModel):
    """创建分组的请求体"""
    name: str = Field(min_length=1, max_length=100, examples=["工作"])
    project_id: int = Field(description="所属项目 id")


class GroupUpdate(BaseModel):
    """更新分组的请求体"""
    name: str | None = Field(default=None, min_length=1, max_length=100)


class GroupResponse(BaseModel):
    """分组响应模型"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    sort_order: int
    created_at: datetime
    owner_id: int
    project_id: int | None


class GroupReorder(BaseModel):
    """分组拖拽排序的请求体"""
    project_id: int = Field(description="所属项目 id")
    ordered_ids: list[int] = Field(min_length=1, description="重排后的分组 id 列表，按先后顺序排列")


# ---- Todo 模式 ----

class TodoCreate(BaseModel):
    """创建 Todo 的请求体"""
    title: str = Field(min_length=1, max_length=200, examples=["买牛奶"])
    description: str | None = Field(default=None, max_length=500, examples=["去超市买两盒牛奶"])
    priority: int = Field(default=1, ge=1, le=5, description="优先级 1-5")
    color: str | None = Field(
        default=None,
        max_length=20,
        pattern=r"^#[0-9a-fA-F]{6}$",
        description="卡片颜色，十六进制如 #60A5FA；不传表示默认样式",
    )
    group_id: int | None = Field(default=None, description="所属分组 id，不传或 null 表示未分组")
    project_id: int = Field(description="所属项目 id")


class TodoUpdate(BaseModel):
    """更新 Todo 的请求体 - 所有字段可选"""
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    completed: bool | None = None
    priority: int | None = Field(default=None, ge=1, le=5)
    color: str | None = Field(
        default=None, max_length=20, pattern=r"^#[0-9a-fA-F]{6}$", description="卡片颜色；null 表示恢复默认"
    )
    group_id: int | None = Field(default=None, description="移动到指定分组，null 表示移到未分组")


class TodoResponse(BaseModel):
    """Todo 响应模型"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    completed: bool
    priority: int
    color: str | None
    sort_order: int
    created_at: datetime
    owner_id: int
    group_id: int | None
    project_id: int | None


class TodoReorder(BaseModel):
    """分组内拖拽排序的请求体 - 在指定分组内按数组顺序重排"""
    project_id: int = Field(description="所属项目 id")
    group_id: int | None = Field(description="目标分组 id，null 表示未分组")
    ordered_ids: list[int] = Field(min_length=1, description="重排后的 todo id 列表，按先后顺序排列")


# ---- User 模式 ----

class UserCreate(BaseModel):
    """注册用户的请求体

    nickname 在界面层必填；接口层不传时回退为 username，
    既保证展示名永远有值，也兼容老客户端与历史脚本。
    """
    username: str = Field(min_length=3, max_length=50, examples=["zhangsan"])
    nickname: str | None = Field(
        default=None, min_length=1, max_length=20, examples=["张三"], description="展示用昵称，允许重复"
    )
    email: EmailStr = Field(examples=["zhangsan@example.com"])
    password: str = Field(min_length=6, max_length=100)


class UserResponse(BaseModel):
    """用户响应模型 - 不暴露密码"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    nickname: str | None = None
    avatar_url: str | None = None
    email: str
    created_at: datetime


class UserUpdate(BaseModel):
    """更新当前用户资料：昵称必填校验、头像只接受本站上传路径"""
    nickname: str | None = Field(default=None, min_length=1, max_length=20)
    avatar_url: str | None = Field(
        default=None, max_length=500, description="头像路径，如 /uploads/xxx.jpg；传 null 表示清除"
    )


# ---- Auth 模式 ----

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ---- 找回密码模式 ----

class ForgotPasswordRequest(BaseModel):
    """申请重置密码的请求体"""
    email: EmailStr = Field(examples=["zhangsan@example.com"])


class ForgotPasswordResponse(BaseModel):
    """申请结果 - 无论邮箱是否存在都返回同样的提示，避免暴露账号"""
    message: str
    # 仅当后端未配置 SMTP（本地开发）时返回重置链接，方便直接调试；线上配置 SMTP 后为 null
    reset_url: str | None = None


class ResetPasswordRequest(BaseModel):
    """用令牌设置新密码的请求体"""
    token: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=6, max_length=100)


class MessageResponse(BaseModel):
    """通用的消息响应"""
    message: str
