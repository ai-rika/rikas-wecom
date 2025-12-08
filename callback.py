from fastapi import Request
from fastapi.responses import PlainTextResponse
from wechatpy.enterprise.crypto import WeChatCrypto
from wechatpy.enterprise import parse_message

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
    request: Request,
    msg_signature: str,
    timestamp: str,
    nonce: str,
    echostr: str,
):
    """
    企业微信配置回调 URL 时的 GET 校验。
    只做验签和返回明文 echostr。
    """
    plain = crypto.check_signature(msg_signature, timestamp, nonce, echostr)
    if isinstance(plain, bytes):
        plain = plain.decode("utf-8")

    logger.info("URL verification success")
    return PlainTextResponse(plain)


async def wecom_callback(
    request: Request,
    msg_signature: str,
    timestamp: str,
    nonce: str,
):
    """
    企业微信客服消息 & 事件回调入口。
    不关心路由，只负责：
      1. 解密 XML
      2. 解析事件类型
      3. 调用 sync_msg 拉取消息
      4. 把 msg_list 交给 sessions.process_sync_msg_list 处理
    """
    raw_xml = await request.body()

    decrypted_xml = crypto.decrypt_message(raw_xml, msg_signature, timestamp, nonce)
    xml_data = decrypted_xml.decode("utf-8") if isinstance(decrypted_xml, bytes) else decrypted_xml

    msg = parse_message(decrypted_xml)
    logger.info("Decrypted callback xml: %s", xml_data)

    event = msg._data.get("Event")
    if event != EVENT_KF_MSG_OR_EVENT:
        logger.info("Non kf_msg_or_event event, ignored: %s", event)
        return PlainTextResponse("success")

    open_kfid = msg._data.get("OpenKfId")
    token = msg._data.get("Token")

    sync_data = await fetch_kf_messages(open_kfid, token)
    msg_list = sync_data.get("msg_list", [])

    await process_sync_msg_list(open_kfid, msg_list)

    return PlainTextResponse("success")
