"""
文件上传路由
要点:
  - 认证保护，仅登录用户可上传
  - 校验上传文件为图片（content-type + 扩展名双重校验）
  - 用 uuid 生成唯一文件名，避免冲突与路径穿越
  - 存到 backend/uploads/，通过 main.py 挂载的 /uploads 静态提供
"""

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.auth import get_current_user
from app.models import User

router = APIRouter(prefix="/uploads", tags=["上传"])

# 上传目录：backend/uploads
UPLOAD_DIR = Path(__file__).resolve().parent.parent.parent / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "gif", "webp"}


def _validate_image(file: UploadFile) -> str:
    """校验为图片并返回安全扩展名；不通过则抛 400"""
    content_type = (file.content_type or "").lower()
    filename = (file.filename or "").lower()
    ext = filename.rsplit(".", 1)[-1] if "." in filename else ""

    if not content_type.startswith("image/") or ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="仅支持 jpg/jpeg/png/gif/webp 格式的图片",
        )
    return ext


@router.post("/", status_code=status.HTTP_201_CREATED)
async def upload_file(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """上传一张图片，返回可访问的相对路径"""
    ext = _validate_image(file)
    filename = f"{uuid.uuid4().hex}.{ext}"
    dest = UPLOAD_DIR / filename

    contents = await file.read()
    dest.write_bytes(contents)

    return {"filename": filename, "url": f"/uploads/{filename}"}
