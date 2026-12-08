"""
配置模块 - 管理应用设置
教程要点: 使用 pydantic-settings 管理配置，支持环境变量覆盖
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "FastAPI Todo 教程"
    database_url: str = "sqlite:///./todo.db"
    secret_key: str = "your-secret-key-change-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30


settings = Settings()
