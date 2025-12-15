"""
企业微信回调入口：

- GET /wecom/callback：URL 校验（返回解密后的 echostr 明文）
- POST /wecom/callback：客服消息/事件回调
  1) 解密 XML
  2) 判断 Event 是否 kf_msg_or_event
  3) 拉取 sync_msg 消息列表
  4) 交给 sessions.process_sync_msg_list 处理

重要原则：
- 回调处理一定要稳定，避免 500，否则企业微信会重试造成压力
"""

from fastapi import Request
from fastapi.responses import PlainTextResponse
from wechatpy.enterprise.crypto import WeChatCrypto
from wechatpy.enterprise import parse_message
from wechatpy.exceptions import InvalidSignatureException

from config import (
    WE_COM_CORP_ID,
    WE_COM_CALLBACK_TOKEN,
    WE_COM_ENCODING_AES_KEY,
    EVENT_KF_MSG_OR_EVENT,
)
from sessions import fetch_kf_messages, process_sync_msg_list
from utils import logger


crypto = WeChatCrypto(
    WE_COM_CALLBACK_TOKEN,
    WE_COM_ENCODING_AES_KEY,
    WE_COM_CORP_ID,
)


async def wecom_verify(
    msg_signature: str,
    timestamp: str,
    nonce: str,
    echostr: str,
):
    """
    企业微信后台配置回调 URL 时的 GET 校验。
    验签并返回解密后的 echostr 明文。
    """
    try:
        plain = crypto.check_signature(msg_signature, timestamp, nonce, echostr)
        if isinstance(plain, bytes):
            plain = plain.decode("utf-8")
        logger.info("URL verification success")
        return PlainTextResponse(plain)

    except InvalidSignatureException:
        # 校验失败也不返回 500，避免企微重试风暴
        logger.error("URL verification failed: invalid signature")
        return PlainTextResponse("invalid signature", status_code=200)

    except Exception as e:
        logger.exception("URL verification unexpected error: %s", e)
        return PlainTextResponse("error", status_code=200)


async def wecom_callback(
    request: Request,
    msg_signature: str,
    timestamp: str,
    nonce: str,
):
    """
    企业微信客服回调 POST。
    负责解密、分发拉取消息列表并交给 sessions 处理。
    """
    raw_xml = await request.body()

    # 1) 解密 + 解析
    try:
        decrypted_xml = crypto.decrypt_message(raw_xml, msg_signature, timestamp, nonce)
        msg = parse_message(decrypted_xml)
    except InvalidSignatureException:
        logger.error("Callback decrypt failed: invalid signature")
        return PlainTextResponse("success")
    except Exception as e:
        logger.exception("Callback decrypt unexpected error: %s", e)
        return PlainTextResponse("success")

    xml_data = decrypted_xml.decode("utf-8") if isinstance(decrypted_xml, bytes) else decrypted_xml
    logger.info("Decrypted callback xml: %s", xml_data)

    # 2) 只处理 kf_msg_or_event
    try:
        event = msg._data.get("Event")
        if event != EVENT_KF_MSG_OR_EVENT:
            logger.info("Non kf_msg_or_event ignored: %s", event)
            return PlainTextResponse("success")

        open_kfid = msg._data.get("OpenKfId")
        token = msg._data.get("Token")

        # 3) 拉取消息列表
        sync_data = await fetch_kf_messages(open_kfid, token)
        msg_list = sync_data.get("msg_list", [])

        # 4) 交给 sessions 处理
        await process_sync_msg_list(open_kfid, msg_list)

        return PlainTextResponse("success")

    except Exception as e:
        logger.exception("Callback handling failed: %s", e)
        return PlainTextResponse("success")
