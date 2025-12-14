import os
from dotenv import load_dotenv

load_dotenv()

# ---- 来自 .env 的变量 ----
WE_COM_CORP_ID = os.getenv("WE_COM_CORP_ID", "")
WE_COM_APP_SECRET = os.getenv("WE_COM_APP_SECRET", "")
WE_COM_CALLBACK_TOKEN = os.getenv("WE_COM_CALLBACK_TOKEN", "")
WE_COM_ENCODING_AES_KEY = os.getenv("WE_COM_ENCODING_AES_KEY", "")
WE_COM_BASE_URL = os.getenv("WE_COM_BASE_URL", "")

# ---- WeCom API 基础配置 ----
TOKEN_ENDPOINT = f"{WE_COM_BASE_URL}/gettoken"
KF_SYNC_ENDPOINT = f"{WE_COM_BASE_URL}/kf/sync_msg"
KF_SEND_ENDPOINT = f"{WE_COM_BASE_URL}/kf/send_msg"
MEDIA_UPLOAD_ENDPOINT = f"{WE_COM_BASE_URL}/media/upload"

# ---- 通用配置 ----
ACCESS_TOKEN_SKEW_SECONDS = 60  # 提前刷新 access_token 的秒数
SYNC_LIMIT = 1000               # sync_msg 每次拉取条数（生产建议 500~1000）

# origin: 3 = 客户, 4 = 系统
ORIGIN_CUSTOMER = 3
ORIGIN_SYSTEM = 4

# 事件常量
EVENT_KF_MSG_OR_EVENT = "kf_msg_or_event"
EVENT_TYPE_ENTER_SESSION = "enter_session"
EVENT_TYPE_MSG_SEND_FAIL = "msg_send_fail"

# 欢迎语
GREETING_TEXT = "您好，我是 AI 客服，有什么可以帮您的吗？"
GREETING_COOLDOWN_SECONDS = 86400

# 去重缓存大小上限
MAX_MESSAGE_AGE_SECONDS = 600
MAX_PROCESSED_CACHE_SIZE = 5000
