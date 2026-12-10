"""
找回密码 - 重置令牌的签发、校验与作废

安全约定:
  - 数据库只存令牌的 SHA-256 摘要，泄漏数据库也无法直接重置密码
  - 令牌一次性使用，有效期由 settings.reset_token_expire_minutes 控制
  - 重新申请会作废该用户此前未使用的令牌
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from sqlalchemy.orm import Session

from app.config import settings
from app.models import PasswordResetToken, User


def _now() -> datetime:
    """统一使用不带时区的 UTC 时间，避免 SQLite 读回 naive 时间后比较报错"""
    return datetime.now(UTC).replace(tzinfo=None)


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_reset_token(db: Session, user: User) -> str:
    """签发新的重置令牌，并作废该用户此前未使用的令牌，返回明文令牌"""
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at.is_(None),
    ).delete(synchronize_session=False)

    raw_token = secrets.token_urlsafe(32)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=_hash_token(raw_token),
            expires_at=_now() + timedelta(minutes=settings.reset_token_expire_minutes),
        )
    )
    db.commit()
    return raw_token


def find_valid_token(db: Session, raw_token: str) -> PasswordResetToken | None:
    """按明文令牌查找可用记录；不存在、已使用、已过期都返回 None"""
    record = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == _hash_token(raw_token))
        .first()
    )
    if record is None or record.used_at is not None:
        return None
    if record.expires_at <= _now():
        return None
    return record


def consume_token(db: Session, record: PasswordResetToken) -> None:
    """标记令牌已使用，并顺带作废该用户其它未使用的令牌"""
    now = _now()
    record.used_at = now
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == record.user_id,
        PasswordResetToken.used_at.is_(None),
    ).update({"used_at": now}, synchronize_session=False)
    db.commit()


def can_request_again(db: Session, user: User) -> bool:
    """冷却期内不允许重复申请，防止刷接口发信"""
    latest = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.user_id == user.id)
        .order_by(PasswordResetToken.id.desc())
        .first()
    )
    if latest is None or latest.created_at is None:
        return True
    return _now() - latest.created_at >= timedelta(seconds=settings.reset_request_cooldown_seconds)


def build_reset_url(raw_token: str) -> str:
    """拼接前端重置页链接，如 http://localhost:5173/reset-password?token=xxx"""
    base = settings.frontend_base_url.rstrip("/")
    return f"{base}/reset-password?token={quote(raw_token, safe='')}"
