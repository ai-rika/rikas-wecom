from utils import logger


async def call_ai(user_id: str, content: str) -> str:
    """调用 AI 服务生成回复（占位实现，后续替换为真实 LLM 调用）。"""
    logger.info("Calling AI for user=%s, content=%s", user_id, content)
    # TODO: 替换为真实模型调用
    return f"AI客服回复：{content}"
