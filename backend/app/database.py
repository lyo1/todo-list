"""
数据库模块 - SQLAlchemy 配置
教程要点: 使用 SQLAlchemy 2.0 风格配置数据库连接和会话管理
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

# check_same_thread 仅适用于 SQLite；PostgreSQL 等其他数据库不接受该参数
_connect_args = (
    {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
)
engine = create_engine(settings.database_url, connect_args=_connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    """数据库会话依赖项 - 每个请求创建一个会话，请求结束后关闭"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
