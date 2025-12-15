"""
Sessions 层（Input + Transfer 调度）：

职责边界（按你最新要求）：
- sessions 只做：
  1) Input：fetch_kf_messages 拉取 msg_list
  2) 去重/过滤历史
  3) Transfer：把企微 item 转为内部 processed_payload
  4) 把 processed_payload 交给 messages.handle_processed_payload（后续 call_ai + 发送都在 messages）

- sessions 不做：
  - 不直接调用 llm.call_ai
  - 不处理 payload -> wecom 的转换
  - 不直接发送企微消息（全部交给 messages）
"""

import time
import httpx
from typing import Dict, Set, List, Tuple

from utils import logger
from access_token import get_corp_access_token
from transfer import wecom_item_to_processed_payload
from messages import handle_processed_payload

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

# =========================
# 进程内缓存（生产建议换 Redis/DB）
# =========================

# 每个 open_kfid 的拉取 cursor
CURSOR_CACHE: Dict[str, str] = {}

# 已处理 msgid 的去重集合
PROCESSED_MSG_IDS: Set[str] = set()

# (open_kfid, external_userid) -> last greet timestamp
LAST_GREETING_AT: Dict[Tuple[str, str], float] = {}

# 服务启动时间，用于过滤历史补偿消息
SERVICE_START_TS = time.time()


def remember_processed_msg(msgid: str) -> None:
    """
    记录已处理 msgid，用于去重。
    达到上限后直接清空（简单策略），避免集合无限增长。

    Args:
        msgid: sync_msg 返回的消息唯一 ID
    """
    if len(PROCESSED_MSG_IDS) >= MAX_PROCESSED_CACHE_SIZE:
        PROCESSED_MSG_IDS.clear()
        logger.info("Processed msg cache cleared")
    PROCESSED_MSG_IDS.add(msgid)


def _should_skip_old_message(send_time: int) -> bool:
    """
    判断是否需要跳过“历史补偿消息”。

    规则：
    - 企微可能在服务重启后补发历史消息
    - 如果消息时间早于“服务启动时间 - MAX_MESSAGE_AGE_SECONDS”，认为是历史补偿，跳过

    Args:
        send_time: 企微返回的秒级 epoch

    Returns:
        True 表示跳过
    """
    return send_time < SERVICE_START_TS - MAX_MESSAGE_AGE_SECONDS


async def fetch_kf_messages(open_kfid: str, token: str) -> dict:
    """
    Input：调用企业微信客服 sync_msg 接口，按 cursor 增量拉取消息。

    Args:
        open_kfid: 客服账号 OpenKfId（来自回调 XML）
        token: 回调 XML 中的 Token（sync_msg 请求体必填）

    Returns:
        dict: 企微返回 JSON（包含 errcode/msg_list/next_cursor 等）
    """
    # access_token 获取失败时不要抛出到回调外层，避免 callback 500
    try:
        access_token = await get_corp_access_token()
    except Exception as e:
        logger.exception("get_corp_access_token failed: %s", e)
        return {"errcode": 40001, "errmsg": "failed to get access_token"}

    cursor = CURSOR_CACHE.get(open_kfid, "")

    params = {"access_token": access_token}
    payload = {
        "cursor": cursor,
        "limit": SYNC_LIMIT,
        "token": token,
        "open_kfid": open_kfid,
    }

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(KF_SYNC_ENDPOINT, params=params, json=payload)
        data = resp.json()

    if data.get("errcode") != 0:
        logger.error("sync_msg failed: %s", data)
        return data

    # 更新 cursor，确保下次增量拉取
    next_cursor = data.get("next_cursor")
    if next_cursor:
        CURSOR_CACHE[open_kfid] = next_cursor

    return data


def _build_greeting_payload(open_kfid: str, external_userid: str) -> dict:
    """
    构造“欢迎语”的内部 payload，交给 messages 统一处理。

    注意：
    - 这里不直接发消息
    - 由 messages.handle_processed_payload -> llm.call_ai -> transfer -> send 完成整链路

    Args:
        open_kfid: 客服账号
        external_userid: 客户 external_userid

    Returns:
        内部 ProcessedMessagePayload-ish
    """
    return {
        "customer": {"name": ""},
        "date_time": "",
        "description": "wecom_kf_system_greeting",

        "platform": "wecom",
        "platform_from_id": open_kfid,
        "platform_to_id": external_userid,

        "channel": "wecom_kf",
        "channel_id": open_kfid,
        "channel_to_id": external_userid,

        "original_type": "text/plain",
        "content_type": "text",
        "content": GREETING_TEXT,
    }


async def handle_session_event(open_kfid: str, event_item: dict) -> None:
    """
    处理系统事件（origin=ORIGIN_SYSTEM, msgtype=event）：

    - enter_session：发送欢迎语（带冷却）
    - msg_send_fail：记录失败原因

    Args:
        open_kfid: 客服账号 OpenKfId
        event_item: sync_msg 返回的一条事件 item
    """
    if "event" not in event_item:
        logger.warning("Session event item without 'event': %s", event_item)
        return

    event_type = event_item["event"].get("event_type")
    external_userid = event_item["event"].get("external_userid")

    logger.info("Session event: %s, external_userid=%s", event_type, external_userid)

    if not external_userid:
        logger.warning("Session event missing external_userid: %s", event_item)
        return

    if event_type == EVENT_TYPE_ENTER_SESSION:
        key = (open_kfid, external_userid)
        now = time.time()
        last_ts = LAST_GREETING_AT.get(key, 0.0)

        # 冷却内不重复欢迎
        if now - last_ts < GREETING_COOLDOWN_SECONDS:
            logger.info("Skip greeting, still in cooldown: %s", key)
            return

        LAST_GREETING_AT[key] = now

        greeting_payload = _build_greeting_payload(open_kfid, external_userid)
        await handle_processed_payload(open_kfid, external_userid, greeting_payload)
        return

    if event_type == EVENT_TYPE_MSG_SEND_FAIL:
        fail_type = event_item["event"].get("fail_type")
        logger.warning("Message send failed, fail_type=%s", fail_type)
        return

    logger.info("Unhandled session event type: %s", event_type)


async def process_sync_msg_list(open_kfid: str, msg_list: List[dict]) -> None:
    """
    主处理函数：
    - 去重
    - 过滤历史消息
    - 事件分流
    - Transfer：企微 item -> processed_payload
    - 移交：processed_payload -> messages.handle_processed_payload

    Args:
        open_kfid: 客服账号 OpenKfId
        msg_list: sync_msg 返回的消息列表
    """
    for item in msg_list:
        msgid = item.get("msgid", "")
        msg_type = (item.get("msgtype") or "").lower()
        origin = item.get("origin")
        send_time = item.get("send_time")

        # 1) 过滤历史补偿消息
        if isinstance(send_time, int) and _should_skip_old_message(send_time):
            logger.info("Skip old message, msgid=%s, send_time=%s", msgid, send_time)
            continue

        # 2) 去重
        if msgid and msgid in PROCESSED_MSG_IDS:
            logger.info("Skip already processed msgid: %s", msgid)
            continue
        if msgid:
            remember_processed_msg(msgid)

        # 3) 系统事件（msgtype=event, origin=system）
        if msg_type == "event" and origin == ORIGIN_SYSTEM:
            await handle_session_event(open_kfid, item)
            continue

        # 4) 只处理客户消息
        if origin != ORIGIN_CUSTOMER:
            logger.info("Unhandled origin=%s msg_type=%s", origin, msg_type)
            continue

        external_userid = item.get("external_userid", "")
        if not external_userid:
            logger.warning("Customer message missing external_userid: %s", item)
            continue

        # 5) Transfer：企微 item -> 内部 processed_payload
        processed_payload = wecom_item_to_processed_payload(open_kfid, item)
        logger.info(
            "Transfer done. msgid=%s content_type=%s external_userid=%s",
            msgid,
            processed_payload.get("content_type"),
            external_userid,
        )

        # 6) 移交给 messages：call_ai + payload<->wecom 转换 + 发送都在 messages 内部
        await handle_processed_payload(open_kfid, external_userid, processed_payload)
