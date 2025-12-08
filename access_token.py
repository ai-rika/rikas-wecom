import time
import httpx
from typing import Dict, Union
from config import WE_COM_CORP_ID, WE_COM_APP_SECRET, TOKEN_ENDPOINT, ACCESS_TOKEN_SKEW_SECONDS
from utils import logger

TOKEN_CACHE: Dict[str, Union[str, float]] = {"value": None, "expires_at": 0.0}


async def get_corp_access_token() -> str:
    """获取并缓存企业微信 access_token。"""
    now = time.time()
    cached_token = TOKEN_CACHE["value"]
    expires_at = TOKEN_CACHE["expires_at"]

    if cached_token and expires_at > now:
        return str(cached_token)

    params = {"corpid": WE_COM_CORP_ID, "corpsecret": WE_COM_APP_SECRET}
    async with httpx.AsyncClient() as client:
        resp = await client.get(TOKEN_ENDPOINT, params=params)
        data = resp.json()

    if data.get("errcode") != 0:
        logger.error("Failed to get access_token: %s", data)
        raise RuntimeError(f"Failed to get access_token: {data}")

    access_token = data["access_token"]
    expires_in = int(data.get("expires_in", 7200))

    TOKEN_CACHE["value"] = access_token
    TOKEN_CACHE["expires_at"] = now + expires_in - ACCESS_TOKEN_SKEW_SECONDS

    logger.info("Refreshed access_token")
    return access_token
