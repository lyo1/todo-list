"""
用户路由 - 注册、登录与找回密码
教程要点:
  - APIRouter 拆分路由模块
  - OAuth2PasswordRequestForm 处理登录表单
  - 返回 JWT 令牌
  - 一次性令牌实现找回密码（不存明文、带有效期）
"""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.auth import create_access_token, get_current_user, hash_password, verify_password
from app.database import get_db
from app.mailer import send_password_reset_email, smtp_configured
from app.models import User
from app.password_reset import (
    build_reset_url,
    can_request_again,
    consume_token,
    create_reset_token,
    find_valid_token,
)
from app.schemas import (
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    MessageResponse,
    ResetPasswordRequest,
    Token,
    UserCreate,
    UserResponse,
    UserUpdate,
)

router = APIRouter(prefix="/auth", tags=["认证"])

# 无论邮箱是否注册都返回同一句提示，避免被用来探测账号是否存在
_FORGOT_PASSWORD_MESSAGE = "如果该邮箱已注册，我们已发送重置链接，请查收邮件（也看一下垃圾箱）"


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(user_in: UserCreate, db: Session = Depends(get_db)):
    """注册新用户"""
    if db.query(User).filter(User.username == user_in.username).first():
        raise HTTPException(status_code=400, detail="用户名已存在")
    if db.query(User).filter(User.email == user_in.email).first():
        raise HTTPException(status_code=400, detail="邮箱已被注册")

    user = User(
        username=user_in.username,
        # 界面层昵称必填；接口层没传时退回用户名，保证展示名永远有值
        nickname=(user_in.nickname or user_in.username).strip(),
        email=user_in.email,
        hashed_password=hash_password(user_in.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """登录获取 JWT 令牌 (Swagger UI 中点击 Authorize 按钮即可使用)"""
    user = db.query(User).filter(User.username == form.username).first()
    if not user or not verify_password(form.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    token = create_access_token(data={"sub": user.username})
    return Token(access_token=token)


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    """获取当前登录用户信息"""
    return current_user


@router.patch("/me", response_model=UserResponse)
def update_me(
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """更新当前用户的昵称与头像

    - 只处理请求里显式出现的字段，没传的保持原样
    - 头像必须是本站上传接口返回的 /uploads/ 路径，避免被写成任意外链
    - avatar_url 传空或 null 表示清除，回退到首字母兜底头像
    """
    data = payload.model_dump(exclude_unset=True)

    if "nickname" in data:
        nickname = (data["nickname"] or "").strip()
        if not nickname:
            raise HTTPException(status_code=400, detail="昵称不能为空")
        current_user.nickname = nickname

    if "avatar_url" in data:
        avatar_url = (data["avatar_url"] or "").strip()
        if avatar_url:
            if not avatar_url.startswith("/uploads/") or ".." in avatar_url:
                raise HTTPException(status_code=400, detail="头像地址无效，请重新上传")
            current_user.avatar_url = avatar_url
        else:
            current_user.avatar_url = None

    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """申请重置密码：给注册邮箱发送一次性重置链接

    - 邮箱不存在时同样返回成功提示（防账号枚举）
    - 同一邮箱有冷却时间，防止被刷着发信
    - 未配置 SMTP 的本地环境会直接把 reset_url 返回给前端，并打印到日志
    """
    user = db.query(User).filter(User.email == payload.email).first()
    if user is None:
        return ForgotPasswordResponse(message=_FORGOT_PASSWORD_MESSAGE)

    if not can_request_again(db, user):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="请求过于频繁，请稍后再试",
        )

    raw_token = create_reset_token(db, user)
    reset_url = build_reset_url(raw_token)
    send_password_reset_email(user.email, reset_url)

    # 只有本地开发（未配置 SMTP）才把链接回传，方便直接点开调试
    return ForgotPasswordResponse(
        message=_FORGOT_PASSWORD_MESSAGE,
        reset_url=None if smtp_configured() else reset_url,
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    """用邮件里的令牌设置新密码，令牌一次性使用"""
    record = find_valid_token(db, payload.token)
    if record is None:
        raise HTTPException(status_code=400, detail="重置链接无效或已过期，请重新申请")

    user = db.get(User, record.user_id)
    if user is None:
        raise HTTPException(status_code=400, detail="重置链接无效或已过期，请重新申请")

    user.hashed_password = hash_password(payload.new_password)
    consume_token(db, record)
    return MessageResponse(message="密码已重置，请使用新密码登录")
