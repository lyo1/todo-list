# Todo Demo

一个全栈待办事项应用，采用 **工作区 → 项目 → 分组 → 待办** 四级结构，分组以看板（Kanban）样式横向排列，支持分组与待办的拖拽排序，以及项目封面上传。

## 功能特性

- **工作区 / 项目层级**：用户可创建多个工作区，每个工作区下管理多个项目
- **默认工作区**：每个用户都有一个带「默认」标签的默认工作区，**不可删除**，但可以和其它工作区一样拖拽排序；删除其它工作区时，其下项目会自动迁入默认工作区，不会丢数据
- **看板分组**：项目内以横向看板展示分组，待办在分组内纵向堆叠成卡片
- **弹窗新建待办**：每个分组底部有「添加待办」卡片，点击后以弹窗填写标题、描述、优先级、分组与卡片颜色
- **卡片自定义颜色**：待办卡片可设置颜色（预设色板 + 取色器），以左侧色条和浅色底呈现，编辑时同样可调整
- **拖拽排序**：分组间、分组内待办均可拖拽排序；跨分组移动待办自动落到目标分组末尾
- **项目封面与描述**：创建/编辑项目时可上传封面图片，填写描述
- **JWT 认证**：注册 / 登录，接口基于 Bearer Token 鉴权
- **找回密码**：注册邮箱接收一次性重置链接（30 分钟有效、用后即废）；本地未配置 SMTP 时链接会直接显示在页面上，方便调试
- **多人协作**：项目可邀请其他注册用户加入，共享同一块看板；在「工作区」页可看到「共享给我的项目」及其中的角色
- **四档权限**：只读、读写（可删自己创建的）、管理员、所有者，前后端同时校验

## 默认工作区

每个用户有且仅有一个默认工作区（`workspaces.is_default = true`），用于兜住「删工作区但不想丢项目」的场景：

- 首页第一次拉取工作区列表时，如果该用户还没有默认工作区，后端会自动补一个名为「默认工作区」的工作区；老数据库在迁移时会把每个用户最早创建的工作区标记为默认
- 默认工作区**不可编辑、不可删除**：`PATCH /workspaces/{id}` 返回 `400 默认工作区不可重命名`，`DELETE` 返回 `400 默认工作区不可删除`；前端也不显示改名和删除按钮
- 默认工作区**可以拖拽排序**：`POST /workspaces/reorder` 不限制它的位置，前端首页按住卡片左侧的 `⋮⋮` 拖拽即可
- 删除其它工作区时，其下项目（连同分组、待办）会按原有顺序追加到默认工作区末尾，前端也会在删除确认里提示将迁移多少个项目

## 项目协作与权限

项目所有者可以在项目内邀请已注册用户（按用户名或邮箱），并为每个人分配角色。角色权限从低到高：

| 操作 | 只读 viewer | 读写 editor | 管理员 admin | 所有者 owner |
| --- | --- | --- | --- | --- |
| 查看项目、分组、待办、成员 | ✓ | ✓ | ✓ | ✓ |
| 新建/编辑待办、新建/重命名分组、拖拽排序 | ✗ | ✓ | ✓ | ✓ |
| 删除待办 | ✗ | 仅自己创建的 | 任意 | 任意 |
| 删除分组 | ✗ | ✗ | ✓ | ✓ |
| 编辑项目名称、描述 | ✗ | ✗ | ✓ | ✓ |
| 邀请成员、调整角色 | ✗ | ✗ | 仅只读/读写 | 全部（含管理员） |
| 移除成员 | ✗ | ✗ | 仅只读/读写 | 任意成员 |
| 删除项目、转让所有权 | ✗ | ✗ | ✗ | ✓ |

补充约定：

- 每个项目只有一个所有者，`projects.owner_id` 与成员表里的 `owner` 角色保持一致
- 管理员不能调整或移除其他管理员，也不能直接授予管理员权限，只有所有者可以
- 所有者必须先转让所有权才能退出项目；普通成员可以随时主动退出
- 工作区本身仍归创建者私有；被邀请者通过首页「共享给我的项目」进入协作项目
- 首页「新建项目」弹窗可直接选好参与人员和角色，后端 `POST /projects/` 的 `members` 字段一次建好项目与成员；成员按用户名或注册邮箱匹配已注册用户
- 项目卡片上的「编辑」改为弹窗：可改名称、描述、封面，并增删成员、调整角色；成员差异分别走邀请 / 改角色 / 移除三个接口同步
- 后端统一在 `deps.require_project_role` 做角色校验，前端按 `role` 隐藏/禁用操作，避免越权调用

相关接口：`GET /projects/shared`、`GET|POST /projects/{id}/members`、`PATCH|DELETE /projects/{id}/members/{user_id}`、`POST /projects/{id}/transfer`。

## 技术栈

| 层 | 技术 |
| --- | --- |
| 后端 | FastAPI · SQLAlchemy 2.0 · Alembic · SQLite · JWT（`uv` 管理依赖） |
| 前端 | Vue 3 · TypeScript · Vite · Vue Router · Axios |

## 目录结构

```
Todo-Demo/
├── backend/                 # FastAPI 后端
│   ├── app/
│   │   ├── main.py          # 入口：路由注册、CORS、静态文件、中间件
│   │   ├── config.py        # 配置（pydantic-settings，支持环境变量覆盖）
│   │   ├── database.py      # SQLAlchemy 引擎与会话
│   │   ├── models.py        # ORM 模型
│   │   ├── schemas.py       # Pydantic 请求/响应模型
│   │   ├── auth.py          # JWT 签发与校验、密码哈希
│   │   ├── password_reset.py # 重置令牌签发 / 校验 / 作废
│   │   ├── mailer.py        # 重置密码邮件（SMTP，未配置时打印链接）
│   │   ├── deps.py          # 依赖注入（获取当前用户 / 项目访问与角色校验）
│   │   ├── permissions.py   # 协作角色定义与权限判定
│   │   └── routers/         # users / workspaces / projects(含成员) / groups / todos / uploads
│   ├── alembic/versions/    # 数据库迁移
│   ├── uploads/             # 上传的封面图片（运行时生成，不入库）
│   ├── tests/               # pytest 测试（含协作权限用例）
│   ├── pyproject.toml
│   ├── alembic.ini
│   └── readme.md            # 后端说明与部署指令 ←
├── frontend/                # Vue 3 + Vite 前端
│   ├── src/
│   │   ├── api/             # axios 封装与各模块接口
│   │   ├── views/           # WorkspacesView / TodosView / Login / Register / ForgotPassword / ResetPassword
│   │   ├── stores/auth.ts   # 登录态
│   │   └── router/
│   ├── package.json
│   ├── vite.config.ts
│   └── README.md            # 前端说明与部署指令 ←
└── README.md                # 本文件
```

## 本地快速开始

前端开发服务器（默认端口 `5173`）会通过 `API_BASE` 直连后端 `http://localhost:8000`，因此前后端需要同时启动。

### 1. 启动后端

```zsh
cd backend
uv sync                  # 安装依赖（首次）
uv run alembic upgrade head   # 建表 / 迁移
uv run uvicorn app.main:app --reload
```

后端接口文档：http://localhost:8000/docs

### 2. 启动前端

```zsh
cd frontend
npm install              # 安装依赖（首次）
npm run dev
```

访问 http://localhost:5173

## 部署

前后端分开部署，详见各自目录的部署说明：

- 后端部署：[`backend/readme.md`](./backend/readme.md#部署)
- 前端部署：[`frontend/README.md`](./frontend/README.md#部署)

## 环境变量一览

### 后端（`backend/app/config.py`，pydantic-settings，环境变量名不区分大小写）

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./todo.db` | 数据库连接串 |
| `SECRET_KEY` | `your-secret-key-change-in-production` | JWT 签名密钥，**生产环境务必修改** |
| `ALGORITHM` | `HS256` | JWT 签名算法 |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Token 有效期（分钟） |
| `RESET_TOKEN_EXPIRE_MINUTES` | `30` | 找回密码链接有效期（分钟） |
| `FRONTEND_BASE_URL` | `http://localhost:5173` | 重置链接指向的前端地址，需与前端实际访问域名一致 |
| `RESET_REQUEST_COOLDOWN_SECONDS` | `60` | 同一邮箱两次申请重置的最小间隔（秒） |
| `SMTP_HOST` / `SMTP_PORT` | 空 / `587` | 发信服务器；`SMTP_HOST` 为空时视为本地开发，不发信、直接返回重置链接 |
| `SMTP_USER` / `SMTP_PASSWORD` | 空 | SMTP 登录账号（不需要认证可留空） |
| `SMTP_FROM` | 空 | 发件人地址，配置后才会真正发信 |
| `SMTP_USE_TLS` | `true` | 587 端口：连接后用 STARTTLS 升级加密 |
| `SMTP_SSL` | `false` | 465 端口：直接 SSL 连接，此时 `SMTP_USE_TLS` 设为 `false` |

> 本地开发把 `backend/.env.example` 复制成 `backend/.env` 填写即可（`.env` 不入库）；Docker 部署则把同样的变量写在项目根目录 `.env` 或部署平台的环境变量里。`SMTP_HOST`、`SMTP_FROM` 留空时是开发模式：不发信，重置链接直接打印在日志并显示在页面上。

### 前端（构建时注入，`VITE_` 前缀）

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `http://localhost:8000` | 后端 API 基地址；设为空字符串表示前后端同源，走相对路径 |
