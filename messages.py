"""
Messages 层（你要求的职责）：

- 对外只暴露 handle_processed_payload(open_kfid, external_userid, processed_payload)
- 内部做两件事：
  1) 调用 llm.call_ai(processed_payload) -> reply_payload
  2) 调用 transfer.payload_to_wecom_requests(...) -> wecom request bodies
     然后逐条调用 wecom send 接口发送

重要：messages 不再实现 payload<->wecom 的转换逻辑，
转换全部在 transfer.py。
"""

from __future__ import annotations

import httpx
from typing import Any, Dict

from access_token import get_corp_access_token
from config import KF_SEND_ENDPOINT
from utils import logger
from llm import call_ai
from transfer import payload_to_wecom_requests


async def wecom_send_msg(body: Dict[str, Any]) -> Dict[str, Any]:
    """
    实际发送动作：调用企业微信客服 kf/send_msg。

    Args:
        body: transfer 生成的 wecom request body

    Returns:
        WeCom response json
    """
    access_token = await get_corp_access_token()
    params = {"access_token": access_token}

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(KF_SEND_ENDPOINT, params=params, json=body)
        data = resp.json()

    logger.info("kf/send_msg response: %s", data)
    return data


async def handle_processed_payload(open_kfid: str, external_userid: str, processed_payload: Dict[str, Any]) -> None:
    """
    messages 的唯一入口：
    1) LLM：processed_payload -> reply_payload
    2) Transfer：reply_payload -> wecom request bodies
    3) Send：逐条发送

    Args:
        open_kfid: 客服账号 OpenKfId
        external_userid: 客户 external_userid
        processed_payload: Transfer 后的内部标准 payload
    """
    # 1) LLM 产生回复 payload（llm 全程只认 payload）
    reply_payload = await call_ai(processed_payload)

    # 2) transfer 负责把 reply_payload 转成企微发送请求体（可能多条）
    req_bodies = await payload_to_wecom_requests(open_kfid, external_userid, reply_payload)

    # 3) 逐条发送
    for body in req_bodies:
        await wecom_send_msg(body)
