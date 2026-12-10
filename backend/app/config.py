"""
配置模块 - 管理应用设置
教程要点: 使用 pydantic-settings 管理配置，支持 .env 文件与环境变量覆盖
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # 读取 backend/.env（不存在则忽略），同名环境变量优先级更高
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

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
    # SMTP 配置；SMTP_HOST 与 SMTP_FROM 都填写后才会真正发信，
    # 否则视为开发环境：不发信，把重置链接打印到日志并返回给前端
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    # 587 端口用 STARTTLS（true）；465 端口是 SSL 直连（smtp_ssl=true 且 smtp_use_tls=false）
    smtp_use_tls: bool = True
    smtp_ssl: bool = False


settings = Settings()
