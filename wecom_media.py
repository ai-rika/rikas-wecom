"""
企业微信临时素材上传能力（独立文件）：
- 本地文件 -> media/upload -> media_id

供 Transfer 层调用：当 reply_payload 指定 file_path 时，通过此模块换取 media_id。
"""

from __future__ import annotations

import os
import mimetypes
import httpx

from access_token import get_corp_access_token
from config import MEDIA_UPLOAD_ENDPOINT
from utils import logger


def _guess_upload_type(kind: str) -> str:
    """将 kind 映射到企业微信 upload 的 type：image|voice|video|file"""
    k = (kind or "").lower()
    if k in {"audio", "voice"}:
        return "voice"
    if k in {"image", "video", "file"}:
        return k
    return "file"


def _guess_mime(path: str) -> str:
    """根据扩展名猜 MIME，用于 multipart"""
    mt, _ = mimetypes.guess_type(path)
    return mt or "application/octet-stream"


async def upload_media_from_file(kind: str, file_path: str) -> str:
    """
    上传本地文件为临时素材并返回 media_id。

    Args:
        kind: image/voice/video/file（内部类型）
        file_path: 本地文件路径

    Returns:
        media_id: 企业微信临时素材 ID
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"media file not found: {file_path}")

    filename = os.path.basename(file_path)
    mime_type = _guess_mime(file_path)
    upload_type = _guess_upload_type(kind)

    with open(file_path, "rb") as f:
        data = f.read()

    if not data or len(data) <= 5:
        raise ValueError(f"media file too small: {file_path}")

    access_token = await get_corp_access_token()
    params = {"access_token": access_token, "type": upload_type}
    files = {"media": (filename, data, mime_type)}

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(MEDIA_UPLOAD_ENDPOINT, params=params, files=files)
        j = resp.json()

    if j.get("errcode") != 0:
        logger.error("media/upload failed: %s", j)
        raise RuntimeError(f"media/upload failed: {j}")

    media_id = j.get("media_id")
    if not media_id:
        raise RuntimeError(f"media/upload missing media_id: {j}")

    return media_id
