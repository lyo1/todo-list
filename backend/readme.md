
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
      └── test_api.py         # 11 个测试用例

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
