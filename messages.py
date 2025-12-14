import httpx
from typing import Any, Dict, Union

from access_token import get_corp_access_token
from config import KF_SEND_ENDPOINT
from utils import logger


def _fmt(title: str, lines: list[str | None]) -> str:
    body = "\n".join([x for x in lines if x])
    return f"{title}\n{body}".strip()


def _normalize_payload(payload: Union[str, Dict[str, Any], None]) -> Dict[str, Any]:
    """
    兼容旧 llm.call_ai 返回 str 的情况。
    - str -> {"content_type":"text","content": str}
    - None -> {"content_type":"text","content":""}
    - dict -> 原样返回
    """
    if payload is None:
        return {"content_type": "text", "content": ""}
    if isinstance(payload, str):
        return {"content_type": "text", "content": payload}
    if isinstance(payload, dict):
        return payload
    # 其他类型兜底
    return {"content_type": "text", "content": str(payload)}


def render_reply_hint(payload_in: Union[str, Dict[str, Any], None]) -> str:
    """
    将 ProcessedMessagePayload-ish 的回复结构，渲染成【提示文本】。
    当前阶段：无上传接口，所有类型都降级为 text 发送。
    """
    payload = _normalize_payload(payload_in)

    content_type = (payload.get("content_type") or "text").lower()
    content = payload.get("content")

    # 1) 文本
    if content_type == "text":
        return str(content or "")

    # 2) 图片
    if content_type in {"image", "photo"}:
        url = content.get("url") if isinstance(content, dict) else None
        caption = content.get("caption") if isinstance(content, dict) else None
        mime_type = content.get("mime_type") if isinstance(content, dict) else payload.get("original_type")
        return _fmt(
            title="📷 我准备给你发送一张图片",
            lines=[
                f"说明：{caption}" if caption else None,
                f"MIME：{mime_type}" if mime_type else None,
                f"图片URL：{url}" if url else None,
                "（当前版本暂未接入图片上传/发送接口，已先用提示文本代替）",
            ],
        )

    # 3) 语音/音频
    if content_type in {"audio", "voice"}:
        url = content.get("url") if isinstance(content, dict) else None
        mime_type = content.get("mime_type") if isinstance(content, dict) else payload.get("original_type")
        return _fmt(
            title="🎤 我准备给你发送一段语音/音频",
            lines=[
                f"MIME：{mime_type}" if mime_type else None,
                f"音频URL：{url}" if url else None,
                "（当前版本暂未接入语音上传/发送接口，已先用提示文本代替）",
            ],
        )

    # 4) 视频
    if content_type == "video":
        url = content.get("url") if isinstance(content, dict) else None
        caption = content.get("caption") if isinstance(content, dict) else None
        mime_type = content.get("mime_type") if isinstance(content, dict) else payload.get("original_type")
        return _fmt(
            title="🎬 我准备给你发送一个视频",
            lines=[
                f"说明：{caption}" if caption else None,
                f"MIME：{mime_type}" if mime_type else None,
                f"视频URL：{url}" if url else None,
                "（当前版本暂未接入视频上传/发送接口，已先用提示文本代替）",
            ],
        )

    # 5) 文件
    if content_type in {"file", "document"}:
        url = content.get("url") if isinstance(content, dict) else None
        filename = content.get("filename") if isinstance(content, dict) else None
        mime_type = content.get("mime_type") if isinstance(content, dict) else payload.get("original_type")
        return _fmt(
            title="📎 我准备给你发送一个文件",
            lines=[
                f"文件名：{filename}" if filename else None,
                f"MIME：{mime_type}" if mime_type else None,
                f"文件URL：{url}" if url else None,
                "（当前版本暂未接入文件上传/发送接口，已先用提示文本代替）",
            ],
        )

    # 6) 链接
    if content_type == "link":
        if isinstance(content, dict):
            title = content.get("title") or "链接"
            url = content.get("url")
            desc = content.get("desc")
            return _fmt(
                title=f"🔗 我准备给你发送一个链接：{title}",
                lines=[
                    f"描述：{desc}" if desc else None,
                    f"URL：{url}" if url else None,
                    "（当前版本将链接以文本形式发送）",
                ],
            )
        return "🔗 我准备给你发送一个链接（但内容格式不正确）。"

    # 7) 位置
    if content_type == "location":
        if isinstance(content, dict):
            name = content.get("name")
            address = content.get("address")
            lat = content.get("latitude")
            lng = content.get("longitude")
            return _fmt(
                title="📍 我准备给你发送一个位置",
                lines=[
                    f"地点：{name}" if name else None,
                    f"地址：{address}" if address else None,
                    f"坐标：{lat}, {lng}" if (lat is not None and lng is not None) else None,
                    "（当前版本将位置信息以文本形式发送）",
                ],
            )
        return "📍 我准备给你发送一个位置（但内容格式不正确）。"

    # 8) 小程序
    if content_type == "miniprogram":
        if isinstance(content, dict):
            title = content.get("title") or "小程序"
            appid = content.get("appid")
            pagepath = content.get("pagepath")
            return _fmt(
                title=f"🧩 我准备给你发送小程序卡片：{title}",
                lines=[
                    f"appid：{appid}" if appid else None,
                    f"页面：{pagepath}" if pagepath else None,
                    "（当前版本暂未接入小程序卡片发送能力，已先用提示文本代替）",
                ],
            )
        return "🧩 我准备给你发送小程序卡片（但内容格式不正确）。"

    # 9) 菜单消息
    if content_type == "msgmenu":
        return _fmt(
            title="🧾 我准备给你发送一个菜单消息",
            lines=[
                "（当前版本暂未接入菜单消息发送能力，已先用提示文本代替）",
            ],
        )

    # 兜底：未知类型
    return _fmt(
        title=f"ℹ️ 我准备给你发送一种消息：{content_type}",
        lines=[
            "（当前版本暂不支持该类型的真实发送，已先用提示文本代替）",
        ],
    )


async def send_kf_reply(open_kfid: str, external_userid: str, text: str) -> dict:
    """调用微信客服 send_msg 主动发送文本消息。"""
    access_token = await get_corp_access_token()
    params = {"access_token": access_token}

    payload = {
        "touser": external_userid,
        "msgtype": "text",
        "text": {"content": text},
        "open_kfid": open_kfid,
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(KF_SEND_ENDPOINT, params=params, json=payload)
        data = resp.json()

    logger.info("send_msg response: %s", data)
    return data


async def send_kf_payload(open_kfid: str, external_userid: str, payload: Union[str, Dict[str, Any], None]) -> dict:
    """
    统一入口：发送一个“标准载荷”回复。
    当前阶段：所有类型都渲染为提示文本 -> send_kf_reply
    """
    text = render_reply_hint(payload)
    return await send_kf_reply(open_kfid, external_userid, text)
