import time
import httpx
from typing import Dict, Set, List, Tuple, Any

from utils import logger
from messages import send_kf_reply, send_kf_payload
from llm import call_ai
from access_token import get_corp_access_token

from config import (
    KF_SYNC_ENDPOINT,
    SYNC_LIMIT,
    ORIGIN_CUSTOMER,
    ORIGIN_SYSTEM,
    EVENT_TYPE_ENTER_SESSION,
    EVENT_TYPE_MSG_SEND_FAIL,
    GREETING_TEXT,
    GREETING_COOLDOWN_SECONDS,
    MAX_MESSAGE_AGE_SECONDS,
    MAX_PROCESSED_CACHE_SIZE,
)

# 每个 open_kfid 的同步进度
# 生产环境必须换为Redis/DB存储，防止服务重启动导致多次发送信息
CURSOR_CACHE: Dict[str, str] = {}
# 已处理过的消息 id
PROCESSED_MSG_IDS: Set[str] = set()
# (open_kfid, external_userid) -> last_greet_ts
LAST_GREETING_AT: Dict[Tuple[str, str], float] = {}
# 服务启动时间
SERVICE_START_TS = time.time()


def remember_processed_msg(msgid: str) -> None:
    """记录已处理的 msgid，并做简单 size 控制。"""
    if len(PROCESSED_MSG_IDS) >= MAX_PROCESSED_CACHE_SIZE:
        PROCESSED_MSG_IDS.clear()
        logger.info("Processed msg cache cleared")
    PROCESSED_MSG_IDS.add(msgid)


async def fetch_kf_messages(open_kfid: str, token: str) -> dict:
    """调用微信客服 sync_msg 接口，按 cursor 增量拉取消息。"""
    access_token = await get_corp_access_token()
    cursor = CURSOR_CACHE.get(open_kfid, "")

    params = {"access_token": access_token}
    payload = {
        "cursor": cursor,
        "limit": SYNC_LIMIT,
        "token": token,
        "open_kfid": open_kfid,
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(KF_SYNC_ENDPOINT, params=params, json=payload)
        data = resp.json()

    if data.get("errcode") != 0:
        logger.error("sync_msg failed: %s", data)
        return data

    next_cursor = data.get("next_cursor")
    if next_cursor:
        CURSOR_CACHE[open_kfid] = next_cursor

    return data


async def handle_session_event(open_kfid: str, event_item: dict) -> None:
    """处理会话事件：进入会话、发送失败等。"""
    if "event" not in event_item:
        logger.warning("Session event item without 'event': %s", event_item)
        return

    event_type = event_item["event"]["event_type"]
    external_userid = event_item["event"]["external_userid"]
    logger.info("Session event: %s, external_userid=%s", event_type, external_userid)

    if event_type == EVENT_TYPE_ENTER_SESSION:
        key = (open_kfid, external_userid)
        now = time.time()
        last_ts = LAST_GREETING_AT.get(key, 0)

        # 同一用户在冷却时间内就不再打招呼
        if now - last_ts < GREETING_COOLDOWN_SECONDS:
            logger.info("Skip greeting, still in cooldown: %s", key)
            return

        LAST_GREETING_AT[key] = now
        await send_kf_reply(open_kfid, external_userid, GREETING_TEXT)

    elif event_type == EVENT_TYPE_MSG_SEND_FAIL:
        fail_type = event_item["event"].get("fail_type")
        logger.warning("Message send failed, fail_type=%s", fail_type)

    else:
        logger.info("Unhandled session event type: %s", event_type)


def _build_hint_payload_from_customer_item(item: Dict[str, Any]) -> Dict[str, Any]:
    """
    把 sync_msg 的 item（客户侧非文本消息）转换成一个 ProcessedMessagePayload-ish，
    让 send_kf_payload 按 content_type 生成提示文本。
    说明：当前没有上传接口，所以只要能区分类型即可，content 可为空或直接透传子结构。
    """
    msg_type = (item.get("msgtype") or "").lower()

    # 统一映射：我们内部用 content_type 这些值
    mapping = {
        "image": "image",
        "voice": "audio",   # 企业微信里通常叫 voice，这里归一成 audio
        "audio": "audio",
        "video": "video",
        "file": "file",
        "location": "location",
        "link": "link",
        "miniprogram": "miniprogram",
        "msgmenu": "msgmenu",
    }
    content_type = mapping.get(msg_type, msg_type or "unknown")

    # item 里通常会有同名子结构：item["image"]/item["voice"]/...
    # 没有也没关系，messages.py 会生成缺省提示
    content = item.get(msg_type)
    if not isinstance(content, dict):
        content = {}

    # 你标准里有 original_type（MIME），WeCom sync_msg 不一定给，我们先尽量取
    original_type = content.get("mime_type") or content.get("type") or ""

    return {
        "content_type": content_type,
        "original_type": original_type,
        "content": content,
        "description": f"customer_{content_type}",
    }


async def process_sync_msg_list(open_kfid: str, msg_list: List[dict]) -> None:
    """处理 sync_msg 返回的 msg_list。"""
    for item in msg_list:
        msgid = item["msgid"]
        msg_type = item["msgtype"]
        origin = item.get("origin")
        send_time = item.get("send_time")  # 企业微信给的秒级时间戳

        if isinstance(send_time, int):
            # 如果这条消息比服务启动时间早太多，就认为是历史补偿，不处理
            if send_time < SERVICE_START_TS - MAX_MESSAGE_AGE_SECONDS:
                logger.info("Skip old message, msgid=%s, send_time=%s", msgid, send_time)
                continue

        # 去重
        if msgid in PROCESSED_MSG_IDS:
            logger.info("Skip already processed msgid: %s", msgid)
            continue
        remember_processed_msg(msgid)

        # ========== 客户消息 ==========
        if origin == ORIGIN_CUSTOMER:
            external_userid = item.get("external_userid")

            # 文本消息 -> LLM -> 返回 payload/str -> send_kf_payload（messages.py 会兜底）
            if msg_type == "text":
                content = item["text"]["content"]
                logger.info("User %s says: %s", external_userid, content)

                reply_payload = await call_ai(external_userid, content)
                await send_kf_payload(open_kfid, external_userid, reply_payload)
                continue

            # 非文本消息：按类型直接回提示（不走 LLM）
            logger.info("Customer non-text message: type=%s user=%s", msg_type, external_userid)
            hint_payload = _build_hint_payload_from_customer_item(item)
            await send_kf_payload(open_kfid, external_userid, hint_payload)
            continue

        # ========== 系统事件 ==========
        if msg_type == "event" and origin == ORIGIN_SYSTEM:
            await handle_session_event(open_kfid, item)
            continue

        # 其他情况
        logger.info("Unhandled message type=%s, origin=%s", msg_type, origin)
