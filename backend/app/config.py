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

    # ---- 找回密码 ----
    # 重置链接有效期（分钟）
    reset_token_expire_minutes: int = 30
    # 重置链接指向的前端页面地址，用于拼接邮件里的链接
    frontend_base_url: str = "http://localhost:5173"
    # 同一邮箱两次申请的最小间隔（秒），防止刷接口
    reset_request_cooldown_seconds: int = 60
    # SMTP 配置；不填视为开发环境：不真正发信，把重置链接打印到控制台
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True


settings = Settings()
