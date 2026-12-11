"""
FastAPI 教程项目 - 应用入口
教程要点:
  - lifespan 管理应用生命周期（启动时建表）
  - include_router 注册路由模块
  - 自定义异常处理
  - 中间件添加
"""

import logging
import os
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.routers import groups, projects, todos, uploads, users, workspaces


app = FastAPI(
    title="FastAPI Todo 教程",
    description="一个覆盖 FastAPI 核心功能的教程项目",
    version="0.1.0",
)

logger = logging.getLogger("app")


# ---- 中间件 ----
# 注意注册顺序：add_middleware 后注册的在外层。
# 异常兜底在 CORS 内层，返回的 500 响应会再经过 CORS 补上跨域头；
# 否则浏览器会把「后端 500」显示成误导性的 CORS 报错。

@app.middleware("http")
async def catch_unhandled_errors(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception:
        logger.exception("未处理异常: %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "服务器内部错误，请稍后重试"},
        )


# 本地开发默认放行 Vite 的 localhost / 127.0.0.1（dev 5173、preview 4173），
# 避免换个访问地址就被浏览器拦下；部署时用 CORS_ORIGINS 覆盖，多个来源用英文逗号分隔。
DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
]
_cors_env = os.getenv("CORS_ORIGINS", "")
CORS_ORIGINS = [origin.strip() for origin in _cors_env.split(",") if origin.strip()] or DEFAULT_CORS_ORIGINS

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---- 中间件: 记录请求耗时 ----

@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    process_time = time.perf_counter() - start
    response.headers["X-Process-Time"] = f"{process_time:.4f}"
    return response


# ---- 注册路由 ----

app.include_router(users.router)
app.include_router(workspaces.router)
app.include_router(projects.router)
app.include_router(groups.router)
app.include_router(todos.router)
app.include_router(uploads.router)

# ---- 静态文件: 上传的封面图片 ----
_UPLOAD_DIR = Path(__file__).resolve().parent.parent / "uploads"
_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(_UPLOAD_DIR)), name="uploads")


# ---- 根路由 ----

@app.get("/", tags=["首页"])
async def root():
    return {
        "message": "欢迎使用 FastAPI Todo 教程",
        "docs": "/docs",
        "redoc": "/redoc",
    }


# ---- 全局异常处理 ----

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"detail": "服务器内部错误，请稍后重试"},
    )
