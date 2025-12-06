import httpx
from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse
from wechatpy.enterprise.crypto import WeChatCrypto
from wechatpy.enterprise import parse_message, WeChatClient

from config import (
    WE_COM_CORP_ID,
    WE_COM_APP_SECRET,
    WE_COM_AGENT_ID,
    WE_COM_CALLBACK_TOKEN,
    WE_COM_ENCODING_AES_KEY,
)

app = FastAPI()

# 加解密器：用来做 URL 校验 + 解密消息
crypto = WeChatCrypto(
    WE_COM_CALLBACK_TOKEN,
    WE_COM_ENCODING_AES_KEY,
    WE_COM_CORP_ID,
)

# 企业微信客户端：用来主动调用接口发消息
# wechatpy 会自动管理 access_token，不用你手动刷新。
client = WeChatClient(
    WE_COM_CORP_ID,
    WE_COM_APP_SECRET,
)


async def call_ai(user_id: str, content: str) -> str:
    """
    调用你自己的大模型服务（这里只写一个示例，实际按你自己改）。
    """
    # 例子：调用一个 HTTP 的 chat 接口
    # async with httpx.AsyncClient(timeout=10) as http_client:
    #     resp = await http_client.post(
    #         "https://your-ai-gateway/chat",
    #         json={"user_id": user_id, "message": content},
    #     )
    #     resp.raise_for_status()
    #     data = resp.json()
    #     return data["reply"]

    # 先写一个占位，方便你调试整个链路
    return f"我是 AI 客服，我收到了：{content}"


# ---------- 1. URL 校验（GET） ----------

@app.get("/wecom/callback")
async def wecom_verify(
    msg_signature: str,
    timestamp: str,
    nonce: str,
    echostr: str,
):
    """
    企业微信在你配置回调URL时，会先发 GET 请求来校验。
    我们要用 crypto.check_signature 解出明文 echostr，再原样返回。
    """
    plain = crypto.check_signature(
        msg_signature=msg_signature,
        timestamp=timestamp,
        nonce=nonce,
        echo_str=echostr,
    )
    # plain 是 bytes，直接返回给企业微信
    return PlainTextResponse(plain.decode("utf-8"))


# ---------- 2. 收消息（POST）并转给 AI，再主动发消息 ----------

@app.post("/wecom/callback")
async def wecom_callback(
    request: Request,
    msg_signature: str,
    timestamp: str,
    nonce: str,
):
    """
    企业微信把用户发给「微信客服 / 应用」的消息推到这里（POST）。
    步骤：
      1. 读原始XML密文
      2. 用 crypto.decrypt_message 解密
      3. parse_message 解析成 Python 对象
      4. 调用 AI 生成回复
      5. 用 WeChatClient 主动发消息给用户
    """
    raw_xml = await request.body()

    # 1-2. 解密 XML
    decrypted_xml = crypto.decrypt_message(
        raw_xml, msg_signature, timestamp, nonce
    )

    # 3. 解析成 wechatpy 的消息对象
    msg = parse_message(decrypted_xml)

    # 这里主要处理文本类型，你可以按需扩展 image / event 等
    if msg.type == "text":
        # 企业微信里，这里的 source 通常是用户的userid / 外部联系人id
        user_id = msg.source
        content = msg.content

        # 4. 调用 AI 生成文本回复
        reply_text = await call_ai(user_id, content)

        # 5. 主动发消息给用户
        # 对于“应用消息”，可以用 client.message.send_text：
        client.message.send_text(
            agent_id=WE_COM_AGENT_ID,
            user_id=user_id,
            content=reply_text,
        )

    # 你也可以在这里加一些 event 逻辑，比如会话开始 / 结束记录日志

    # 告诉企业微信“我处理完了”
    return PlainTextResponse("success")
