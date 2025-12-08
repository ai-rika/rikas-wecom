import httpx
from access_token import get_corp_access_token
from config import KF_SEND_ENDPOINT
from utils import logger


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
