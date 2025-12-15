"""
Transfer 层（企微适配统一放这里）：

A) WeCom -> Internal
- wecom_item_to_processed_payload(open_kfid, item)
  将企微 sync_msg item 转为内部 payload（严格两种形态）：
  1) text:
     {"content_type": "text", "content": "...", ...}
  2) multimodal_llm_input:
     {"content_type": "multimodal_llm_input",
      "content": {"type": "...", "url": "...", "caption": "...", "mime_type": "..."},
      ...}

  说明：
  - 企微客服媒体消息一般没有公网 url，这里先给 url=""（后续你接入存储/转链再补）
  - caption 先置空（你也可按需求填默认文案）

B) Internal -> WeCom
- payload_to_wecom_requests(open_kfid, external_userid, reply_payload)
  接受 llm 返回的内部 reply payload（同样严格两种形态），转换成企微发送请求 body 列表。

  支持：
  - text：直接发文本
  - multimodal_llm_input：视 url 协议处理：
    * url=local://<path>  -> 当作本地文件，上传临时素材后发 image/voice/video/file，再发 caption
    * 其他 url（http/https/空）-> 不下载，降级只发 caption 或提示文本

容错：
- 不抛异常导致链路中断
- 媒体上传失败/文件缺失：至少发送 caption（如果有）；否则发通用提示
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from utils import logger
from wecom_media import upload_media_from_file


# =========================
# Common helpers
# =========================

def _epoch_to_iso_z(ts: Optional[int]) -> str:
    """秒级 epoch -> ISO8601 UTC（Z 结尾）。"""
    if not ts:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat().replace("+00:00", "Z")


def _text_req(open_kfid: str, external_userid: str, text: str) -> Dict[str, Any]:
    """构造一条企微文本发送请求 body。"""
    return {
        "touser": external_userid,
        "open_kfid": open_kfid,
        "msgtype": "text",
        "text": {"content": (text or "")[:2048]},
    }


def _guess_mime_from_wecom_msgtype(msgtype: str) -> str:
    """
    基于企微 msgtype 给 mime_type 兜底。
    企微媒体消息本身字段较“平台内”，这里先粗略映射。
    """
    t = (msgtype or "").lower()
    if t == "image":
        return "image/jpeg"
    if t in {"voice", "audio"}:
        return "audio/amr"
    if t == "video":
        return "video/mp4"
    if t == "file":
        return "application/octet-stream"
    return "application/octet-stream"


def _normalize_internal_reply_payload(reply_payload: Any) -> Dict[str, Any]:
    """
    保守兼容：允许 llm 返回 str（当作 text）或 dict（内部 payload）。
    你若保证 llm 一定返回 dict，可保留也可删。
    """
    if isinstance(reply_payload, dict):
        return reply_payload
    if isinstance(reply_payload, str):
        return {"content_type": "text", "content": reply_payload}
    return {"content_type": "text", "content": str(reply_payload)}


def _local_url_to_path(url: str) -> Optional[str]:
    """
    将内部约定的本地资源 URL 转为文件路径。
    约定：local://<path>

    Returns:
        path 或 None
    """
    if not url:
        return None
    if url.startswith("local://"):
        return url.replace("local://", "", 1)
    return None


def _wecom_media_send_body(open_kfid: str, external_userid: str, kind: str, media_id: str) -> Dict[str, Any]:
    """
    构造企微媒体发送 body（image/voice/video/file）。

    Args:
        kind: image/voice/video/file（内部 type）
        media_id: 企业微信临时素材 media_id
    """
    k = (kind or "").lower()
    base = {"touser": external_userid, "open_kfid": open_kfid}

    if k == "image":
        return {**base, "msgtype": "image", "image": {"media_id": media_id}}
    if k in {"voice", "audio"}:
        return {**base, "msgtype": "voice", "voice": {"media_id": media_id}}
    if k == "video":
        return {**base, "msgtype": "video", "video": {"media_id": media_id}}
    return {**base, "msgtype": "file", "file": {"media_id": media_id}}


# =========================
# A) WeCom -> Internal
# =========================

def wecom_item_to_processed_payload(open_kfid: str, item: Dict[str, Any]) -> Dict[str, Any]:
    """
    企微 sync_msg item -> 内部 payload（严格两种形态：text / multimodal_llm_input）。

    Args:
        open_kfid: 客服账号 OpenKfId（回调 XML）
        item: sync_msg 返回 msg_list 的单条

    Returns:
        internal payload（按你的 schema）
    """
    msgtype = (item.get("msgtype") or "").lower()
    send_time = item.get("send_time")

    # 企微侧能拿到 external_userid，但你内部 schema 示例里未强制要求该字段
    # 若你想保留，可放到 platform_from_id/channel_id 等字段（此处先不加，严格对齐示例字段）
    base: Dict[str, Any] = {
        "customer": {"name": ""},
        "date_time": _epoch_to_iso_z(send_time if isinstance(send_time, int) else None),
        "phone_from": "",
        "phone_to": "",
        "platform": "wecom",
        "channel": "wecom_kf",
    }

    # ---- 文本 ----
    if msgtype == "text":
        text_obj = item.get("text") or {}
        return {
            **base,
            "content_type": "text",
            "content": str(text_obj.get("content", "")),
        }

    # ---- 其他全部归一为 multimodal_llm_input ----
    # 注意：企微媒体消息没有可直接访问的 url，这里 url 置空，后续你接入“转链/落盘/OSS”再补 url
    return {
        **base,
        "content_type": "multimodal_llm_input",
        "content": {
            "type": msgtype or "unknown",
            "url": "",
            "caption": "",
            "mime_type": _guess_mime_from_wecom_msgtype(msgtype),
        },
    }


# =========================
# B) Internal -> WeCom
# =========================

async def payload_to_wecom_requests(
    open_kfid: str,
    external_userid: str,
    reply_payload_in: Any,
) -> List[Dict[str, Any]]:
    """
    内部 reply payload（严格：text / multimodal_llm_input）-> 企微发送请求 body 列表。

    规则：
    - text：发一条文本
    - multimodal_llm_input：
        * 若 url=local://path -> 上传临时素材，发媒体，再发 caption（若有）
        * 否则（http/https/空）-> 不下载，只发 caption 或提示文本

    容错：
    - 文件不存在/上传失败：至少发 caption（若有）；否则发通用提示文本
    """
    reply_payload = _normalize_internal_reply_payload(reply_payload_in)
    ct = str(reply_payload.get("content_type") or "text").lower()

    # ---- text ----
    if ct == "text":
        return [_text_req(open_kfid, external_userid, str(reply_payload.get("content") or ""))]

    # ---- multimodal ----
    if ct == "multimodal_llm_input":
        mm = reply_payload.get("content") or {}
        if not isinstance(mm, dict):
            return [_text_req(open_kfid, external_userid, "多模态回复 content 格式不正确，已降级为文本。")]

        mm_type = str(mm.get("type") or "file").lower()  # image/voice/video/file
        mm_url = str(mm.get("url") or "")
        mm_caption = str(mm.get("caption") or "")
        # mime_type 当前对企微 send 不关键，但保留字段用于你未来扩展
        _ = str(mm.get("mime_type") or "")

        # caption 先准备：确保失败时也能发出去
        caption_req = _text_req(open_kfid, external_userid, mm_caption) if mm_caption else None

        # 1) 仅支持 local:// 这种“内部可解析资源”，其他 url 不下载
        file_path = _local_url_to_path(mm_url)

        if not file_path:
            # url 不是 local:// 或为空：不下载，降级文本
            if caption_req:
                return [caption_req]
            # 没 caption 就给提示
            if mm_url:
                return [_text_req(open_kfid, external_userid, f"已收到{mm_type}（含链接），当前不解析链接内容，请补充文字说明。")]
            return [_text_req(open_kfid, external_userid, f"已收到{mm_type}，请补充文字说明你的诉求。")]

        # 2) local://path：尝试上传临时素材
        try:
            media_id = await upload_media_from_file(mm_type, file_path)
        except Exception as e:
            logger.error("media upload failed, fallback to text. type=%s path=%s err=%s", mm_type, file_path, e)
            if caption_req:
                return [caption_req]
            return [_text_req(open_kfid, external_userid, f"当前暂无法发送{mm_type}，请改用文字描述。")]

        # 3) 上传成功：发媒体 + 可选发 caption
        reqs: List[Dict[str, Any]] = [_wecom_media_send_body(open_kfid, external_userid, mm_type, media_id)]
        if caption_req:
            reqs.append(caption_req)
        return reqs

    # ---- fallback ----
    return [_text_req(open_kfid, external_userid, f"暂不支持该回复类型({ct})，请发送文字描述。")]
