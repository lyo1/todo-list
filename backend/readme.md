
##  项目结构
  fastapi-demo/
  ├── pyproject.toml          # 项目依赖管理
  ├── app/
  │   ├── main.py             # 应用入口: lifespan、中间件、路由注册
  │   ├── config.py           # 配置管理 (pydantic-settings)
  │   ├── database.py         # SQLAlchemy 数据库配置
  │   ├── models.py           # ORM 模型 (User, Todo)
  │   ├── schemas.py          # Pydantic 请求/响应模式
  │   ├── auth.py             # JWT 认证 + 密码哈希
  │   └── routers/
  │       ├── users.py        # 注册、登录、获取当前用户
  │       └── todos.py        # Todo CRUD + 分页过滤
  └── tests/
      ├── conftest.py         # 测试配置 (内存数据库、fixtures)
      ├── test_api.py         # 接口测试
      └── test_collaboration.py  # 协作与角色权限测试

  覆盖的 FastAPI 核心知识点

  ┌──────────────────────────────────────────┬───────────────────────────┐
  │                  知识点                  │           文件            │
  ├──────────────────────────────────────────┼───────────────────────────┤
  │ 路由与 HTTP 方法 (GET/POST/PATCH/DELETE) │ routers/todos.py          │
  ├──────────────────────────────────────────┼───────────────────────────┤
  │ 路径参数与查询参数 (分页、过滤)          │ routers/todos.py          │
  ├──────────────────────────────────────────┼───────────────────────────┤
  │ 请求体验证 (Pydantic BaseModel + Field)  │ schemas.py                │
  ├──────────────────────────────────────────┼───────────────────────────┤
  │ 响应模型 (response_model)                │ 各路由                    │
  ├──────────────────────────────────────────┼───────────────────────────┤
  │ 依赖注入 (Depends)                       │ auth.py, database.py      │
  ├──────────────────────────────────────────┼───────────────────────────┤
  │ 数据库集成 (SQLAlchemy 2.0)              │ database.py, models.py    │
  ├──────────────────────────────────────────┼───────────────────────────┤
  │ JWT 认证 (OAuth2 + Bearer Token)         │ auth.py, routers/users.py │
  ├──────────────────────────────────────────┼───────────────────────────┤
  │ 中间件 (请求耗时)                        │ app/main.py               │
  ├──────────────────────────────────────────┼───────────────────────────┤
  │ 生命周期管理 (lifespan)                  │ app/main.py               │
  ├──────────────────────────────────────────┼───────────────────────────┤
  │ 全局异常处理                             │ app/main.py               │
  ├──────────────────────────────────────────┼───────────────────────────┤
  │ 自动化测试 (TestClient + 内存数据库)     │ tests/                    │
  └──────────────────────────────────────────┴───────────────────────────┘


##  启动方式
```zsh
  source .venv/bin/activate
  uv run uvicorn app.main:app --reload
```
  然后访问 http://localhost:8000/docs 即可看到交互式 API 文档，可以直接在页面上注册用户、登录获取 Token、创建和管理 Todo。

## Alembic 常用命令
```zsh  
  # 查看当前迁移版本
  alembic current

  # 修改 models.py 后，自动生成迁移
  alembic revision --autogenerate -m "add xxx column"

  # 执行所有未应用的迁移
  alembic upgrade head

  # 回退一个版本
  alembic downgrade -1

  # 查看迁移历史
  alembic history
```

## 部署

### 环境要求

- Python `>= 3.12`（见 `.python-version`）
- 推荐使用 [`uv`](https://docs.astral.sh/uv/) 管理依赖与虚拟环境

### 1. 安装依赖

```zsh
cd backend
uv sync          # 会自动创建 .venv 并安装 pyproject.toml 中的依赖
```

> 仅安装生产依赖（不含 pytest 等开发工具）：`uv sync --no-dev`。
> 注意 `uvicorn` 目前在 `dependency-groups.dev` 中，生产环境若用 `--no-dev`，请确保通过其他方式提供 uvicorn，或将其移入主依赖。

### 2. 配置环境变量

配置项定义在 `app/config.py`，由 pydantic-settings 读取，**环境变量名不区分大小写**。生产环境至少应设置：

```zsh
export SECRET_KEY="请替换为一个足够长的随机字符串"
export DATABASE_URL="sqlite:///./todo.db"      # 或其他数据库连接串
export ACCESS_TOKEN_EXPIRE_MINUTES="30"
```

> `SECRET_KEY` 有默认值，**生产环境必须替换**，否则 JWT 可被伪造。
> 当前 `Settings` 未启用 `.env` 文件加载，需通过进程环境变量或启动脚本注入。

### 3. 执行数据库迁移

```zsh
cd backend
uv run alembic upgrade head
```

首次部署会创建全部表结构；后续每次拉取到新迁移都需重新执行。

### 4. 启动服务

**开发模式**（热重载，仅本机访问）：

```zsh
uv run uvicorn app.main:app --reload
```

**生产模式**（监听所有网卡、多 worker）：

```zsh
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
```

或使用 gunicorn 托管 uvicorn worker：

```zsh
uv run gunicorn app.main:app -k uvicorn.workers.UvicornWorker \
  --bind 0.0.0.0:8000 --workers 4
```

### 5. 上传目录

项目封面图片保存在 `backend/uploads/`（应用启动时会自动创建）。部署时需确保：

- 运行进程对该目录有**写权限**
- 该目录已被持久化（容器部署时挂载为 volume，避免重启丢失）
- `uploads/.gitignore` 保留了目录占位，实际图片不入库

### 6. CORS 与跨域

`app/main.py` 中 `CORSMiddleware` 的 `allow_origins` 目前写死为 `http://localhost:5173`。
若前端与后端**不同源**部署，需将前端域名加入该列表，或改为从环境变量读取：

```python
allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
```

若前后端**同源**部署（前端静态资源与后端由同一域名提供，见前端 README 的同源方案），则可关闭 CORS 限制。

### 7. 反向代理（Nginx 示例）

建议将 uvicorn/gunicorn 置于 Nginx 之后，由 Nginx 处理静态资源与 TLS：

```nginx
server {
    listen 80;
    server_name api.example.com;

    client_max_body_size 10m;   # 允许上传封面图片

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

### 8. systemd 托管（可选）

`/etc/systemd/system/todo-backend.service`：

```ini
[Unit]
Description=Todo Demo FastAPI Backend
After=network.target

[Service]
User=deploy
WorkingDirectory=/opt/Todo-Demo/backend
Environment=SECRET_KEY=替换为随机密钥
Environment=DATABASE_URL=sqlite:///./todo.db
ExecStart=/opt/Todo-Demo/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 4
Restart=always

[Install]
WantedBy=multi-user.target
```

```zsh
sudo systemctl daemon-reload
sudo systemctl enable --now todo-backend
```

### 9. 验证

```zsh
curl http://127.0.0.1:8000/          # 应返回欢迎信息
curl http://127.0.0.1:8000/docs      # 交互式 API 文档
```

运行测试：

```zsh
cd backend
uv run pytest
```
