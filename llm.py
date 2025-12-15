"""
LLM 层（严格遵守内部 payload 标准）：

只允许两种输出：
1) text
2) multimodal_llm_input（type/url/caption/mime_type）
"""

from __future__ import annotations
import os
from typing import Any, Dict
from utils import logger
from config import (
    WE_COM_FIXED_IMAGE_PATH,
    WE_COM_FIXED_VOICE_PATH,
    WE_COM_FIXED_VIDEO_PATH,
    WE_COM_FIXED_FILE_PATH,
    REPLY_TEXT_ON_IMAGE,
    REPLY_TEXT_ON_VOICE,
    REPLY_TEXT_ON_VIDEO,
    REPLY_TEXT_ON_FILE,
)


def _text_reply(payload: Dict[str, Any], text: str) -> Dict[str, Any]:
    return {
        "customer": payload.get("customer", {"name": ""}),
        "platform": payload.get("platform", ""),
        "channel": payload.get("channel", ""),
        "content_type": "text",
        "content": text,
    }


def _multimodal_reply(
    payload: Dict[str, Any],
    *,
    mtype: str,
    url: str,
    caption: str,
    mime_type: str,
) -> Dict[str, Any]:
    return {
        "customer": payload.get("customer", {"name": ""}),
        "platform": payload.get("platform", ""),
        "channel": payload.get("channel", ""),
        "content_type": "multimodal_llm_input",
        "content": {
            "type": mtype,
            "url": url,
            "caption": caption,
            "mime_type": mime_type,
        },
    }


def _fixed_asset_url(path: str) -> str:
    """
    将本地固定素材路径，声明为内部可解析 URL。
    注意：这里只是“声明”，不保证存在。
    """
    return f"local://{path}"


async def call_ai(payload: Dict[str, Any]) -> Dict[str, Any]:
    ct = str(payload.get("content_type") or "text").lower()
    logger.info("LLM called with content_type=%s", ct)

    # -------- text --------
    if ct == "text":
        user_text = str(payload.get("content") or "")
        return _text_reply(payload, f"AI客服回复：{user_text}")

    # -------- multimodal input --------
    if ct == "multimodal_llm_input":
        mm = payload.get("content") or {}
        if not isinstance(mm, dict):
            return _text_reply(payload, "收到多模态消息，但格式不正确。")

        mm_type = str(mm.get("type") or "").lower()
        user_caption = str(mm.get("caption") or "")

        if mm_type == "image":
            return _multimodal_reply(
                payload,
                mtype="image",
                url=_fixed_asset_url(WE_COM_FIXED_IMAGE_PATH),
                caption=REPLY_TEXT_ON_IMAGE + (f"\n{user_caption}" if user_caption else ""),
                mime_type="image/jpeg",
            )

        if mm_type in {"voice", "audio"}:
            return _multimodal_reply(
                payload,
                mtype="voice",
                url=_fixed_asset_url(WE_COM_FIXED_VOICE_PATH),
                caption=REPLY_TEXT_ON_VOICE + (f"\n{user_caption}" if user_caption else ""),
                mime_type="audio/ogg",
            )

        if mm_type == "video":
            return _multimodal_reply(
                payload,
                mtype="video",
                url=_fixed_asset_url(WE_COM_FIXED_VIDEO_PATH),
                caption=REPLY_TEXT_ON_VIDEO + (f"\n{user_caption}" if user_caption else ""),
                mime_type="video/mp4",
            )

        if mm_type in {"file", "document"}:
            return _multimodal_reply(
                payload,
                mtype="file",
                url=_fixed_asset_url(WE_COM_FIXED_FILE_PATH),
                caption=REPLY_TEXT_ON_FILE + (f"\n{user_caption}" if user_caption else ""),
                mime_type="application/octet-stream",
            )

        return _text_reply(payload, "已收到多模态消息，但当前类型暂不支持。")

    return _text_reply(payload, f"暂不支持 content_type={ct}")
