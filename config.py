"""
配置模块：
- 统一从 .env 读取企业微信相关配置
- 定义 WeCom API 端点
- 定义系统通用常量
- 定义固定素材路径（用于 media/upload）与固定回复文案
"""

import os
from dotenv import load_dotenv

# 加载 .env（默认读取当前工作目录下的 .env）
load_dotenv()

# =========================
# 来自 .env 的变量
# =========================
WE_COM_CORP_ID = os.getenv("WE_COM_CORP_ID", "")
WE_COM_APP_SECRET = os.getenv("WE_COM_APP_SECRET", "")
WE_COM_CALLBACK_TOKEN = os.getenv("WE_COM_CALLBACK_TOKEN", "")
WE_COM_ENCODING_AES_KEY = os.getenv("WE_COM_ENCODING_AES_KEY", "")
WE_COM_BASE_URL = os.getenv("WE_COM_BASE_URL", "https://qyapi.weixin.qq.com/cgi-bin")

# =========================
# WeCom API 基础配置
# =========================
# 获取企业级 access_token（corp_id + corp_secret）
TOKEN_ENDPOINT = f"{WE_COM_BASE_URL}/gettoken"

# 企业微信客服：拉取消息
KF_SYNC_ENDPOINT = f"{WE_COM_BASE_URL}/kf/sync_msg"

# 企业微信客服：发送消息
KF_SEND_ENDPOINT = f"{WE_COM_BASE_URL}/kf/send_msg"

# 临时素材上传：返回 media_id（有效期 3 天）
MEDIA_UPLOAD_ENDPOINT = f"{WE_COM_BASE_URL}/media/upload"

# =========================
# 通用配置
# =========================
# 提前刷新 access_token 的秒数（避免“刚好过期”）
ACCESS_TOKEN_SKEW_SECONDS = 60

# sync_msg 每次拉取条数（生产建议 500~1000）
SYNC_LIMIT = 1000

# origin: 3 = 客户, 4 = 系统
ORIGIN_CUSTOMER = 3
ORIGIN_SYSTEM = 4

# 回调事件常量
EVENT_KF_MSG_OR_EVENT = "kf_msg_or_event"
EVENT_TYPE_ENTER_SESSION = "enter_session"
EVENT_TYPE_MSG_SEND_FAIL = "msg_send_fail"

# 欢迎语与冷却时间
GREETING_TEXT = "您好，我是 AI 客服，有什么可以帮您的吗？"
GREETING_COOLDOWN_SECONDS = 86400

# 去重相关：历史消息过滤与缓存大小
MAX_MESSAGE_AGE_SECONDS = 600
MAX_PROCESSED_CACHE_SIZE = 5000

# =========================
# 固定素材（用于“收到媒体消息 -> 上传固定素材 -> 回复”）
# 建议你把文件放到项目根目录：
# assets/wecom/reply_image.jpg
# assets/wecom/reply_voice.amr
# assets/wecom/reply_video.mp4
# assets/wecom/reply_file.pdf
# 也可通过 .env 覆盖路径
# =========================
WE_COM_FIXED_IMAGE_PATH = os.getenv("WE_COM_FIXED_IMAGE_PATH", "assets/wecom/reply_image.jpg")
WE_COM_FIXED_VOICE_PATH = os.getenv("WE_COM_FIXED_VOICE_PATH", "assets/wecom/reply_voice.amr")
WE_COM_FIXED_VIDEO_PATH = os.getenv("WE_COM_FIXED_VIDEO_PATH", "assets/wecom/reply_video.mp4")
WE_COM_FIXED_FILE_PATH = os.getenv("WE_COM_FIXED_FILE_PATH", "assets/wecom/reply_file.pdf")

# 收到不同媒体类型时的固定文案（可在 .env 覆盖）
REPLY_TEXT_ON_IMAGE = os.getenv("REPLY_TEXT_ON_IMAGE", "已收到您的图片，我们会尽快处理。")
REPLY_TEXT_ON_VOICE = os.getenv("REPLY_TEXT_ON_VOICE", "已收到您的语音，我们会尽快处理。")
REPLY_TEXT_ON_VIDEO = os.getenv("REPLY_TEXT_ON_VIDEO", "已收到您的视频，我们会尽快处理。")
REPLY_TEXT_ON_FILE = os.getenv("REPLY_TEXT_ON_FILE", "已收到您的文件，我们会尽快处理。")
