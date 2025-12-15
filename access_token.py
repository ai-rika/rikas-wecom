"""
本模块负责：
- 从企业微信官方接口获取 corp_access_token
- 在进程内做简单缓存，避免频繁请求
- 在 token 即将过期前提前刷新（skew）

注意：
- 这里使用的是「企业微信自建应用 / 客服接口」的 corp access_token
- corp_id + corp_secret 必须来自同一个企业、同一个应用
"""

import time
import httpx
from typing import Dict, Union

from config import (
    WE_COM_CORP_ID,
    WE_COM_APP_SECRET,
    TOKEN_ENDPOINT,
    ACCESS_TOKEN_SKEW_SECONDS,
)
from utils import logger


# =========================
# 进程内 token 缓存
# =========================
# value: access_token 字符串
# expires_at: 过期时间戳（秒），在此之前都认为 token 有效
TOKEN_CACHE: Dict[str, Union[str, float]] = {
    "value": None,
    "expires_at": 0.0,
}


async def get_corp_access_token() -> str:
    """
    获取企业微信 corp_access_token（带本地缓存）。

    调用流程：
    1. 如果本地缓存中有 token，且尚未过期 → 直接返回
    2. 否则调用企业微信 /gettoken 接口
    3. 校验返回结果
    4. 写入缓存并返回

    Raises:
        RuntimeError:
            - 当企业微信返回 errcode != 0
            - 常见原因：corpsecret 错误、corp_id 不匹配、secret 过期
    """
    now = time.time()

    # ===== 1. 尝试使用缓存 =====
    cached_token = TOKEN_CACHE.get("value")
    expires_at = TOKEN_CACHE.get("expires_at", 0.0)

    # 如果 token 存在，且当前时间还没到过期点，则直接使用
    if cached_token and expires_at > now:
        return str(cached_token)

    # ===== 2. 调用企业微信官方接口获取新 token =====
    params = {
        "corpid": WE_COM_CORP_ID,
        "corpsecret": WE_COM_APP_SECRET,
    }

    logger.info(
        "Requesting new corp access_token (corp_id=%s, secret_len=%d)",
        WE_COM_CORP_ID,
        len(WE_COM_APP_SECRET or ""),
    )

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(TOKEN_ENDPOINT, params=params)
        data = resp.json()

    # ===== 3. 校验返回结果 =====
    # 正确返回示例：
    # {
    #   "errcode": 0,
    #   "errmsg": "ok",
    #   "access_token": "xxx",
    #   "expires_in": 7200
    # }
    if data.get("errcode") != 0:
        # 典型错误：
        # - 40001 invalid credential（secret 错 / corp_id 不匹配）
        # - 40013 invalid corpid
        logger.error("Failed to get access_token: %s", data)
        raise RuntimeError(f"Failed to get access_token: {data}")

    access_token = data["access_token"]
    expires_in = int(data.get("expires_in", 7200))

    # ===== 4. 写入缓存 =====
    # 为了防止「刚好过期」的问题，这里提前 ACCESS_TOKEN_SKEW_SECONDS 秒刷新
    TOKEN_CACHE["value"] = access_token
    TOKEN_CACHE["expires_at"] = now + expires_in - ACCESS_TOKEN_SKEW_SECONDS

    logger.info(
        "Refreshed corp access_token, expires_in=%s, skew=%s",
        expires_in,
        ACCESS_TOKEN_SKEW_SECONDS,
    )

    return access_token
