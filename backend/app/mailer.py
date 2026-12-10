"""
邮件发送 - 找回密码邮件

未配置 SMTP 时视为本地开发环境：不真正发信，只把重置链接打印到日志，
接口也会把链接返回给前端，方便直接点开调试。
"""

import logging
import smtplib
from email.message import EmailMessage

from app.config import settings

logger = logging.getLogger(__name__)


def smtp_configured() -> bool:
    """是否已完成发信配置

    填了账号却没填授权码属于“半配置”：此时发信必定失败，
    若当作已配置，用户既收不到邮件、页面上也拿不到重置链接。
    因此这种情况按未配置处理（退回开发模式），并在日志里提示。
    """
    if not (settings.smtp_host and settings.smtp_from):
        return False
    if settings.smtp_user and not settings.smtp_password:
        logger.warning("SMTP_USER 已填写但 SMTP_PASSWORD（授权码）为空，暂按开发模式处理")
        return False
    return True


def send_password_reset_email(to_email: str, reset_url: str) -> bool:
    """发送重置密码邮件；返回是否真正发送成功"""
    if not smtp_configured():
        logger.warning("SMTP 未配置，[开发模式] %s 的密码重置链接: %s", to_email, reset_url)
        return False

    message = EmailMessage()
    message["Subject"] = "重置你的 Todo 密码"
    message["From"] = settings.smtp_from
    message["To"] = to_email
    message.set_content(
        "你好：\n\n"
        f"我们收到了重置密码的请求，请打开下面的链接设置新密码（{settings.reset_token_expire_minutes} 分钟内有效）：\n\n"
        f"{reset_url}\n\n"
        "如果这不是你本人的操作，请忽略这封邮件，你的密码不会被修改。\n"
    )

    try:
        # 465 端口是 SSL 直连，587 端口是明文连接后 STARTTLS 升级
        if settings.smtp_ssl:
            server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=10)
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10)

        with server:
            if not settings.smtp_ssl and settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(message)
        return True
    except (smtplib.SMTPException, OSError):
        # 发信失败不回滚令牌，用户可稍后重新申请
        logger.exception("发送重置密码邮件失败: %s", to_email)
        return False
