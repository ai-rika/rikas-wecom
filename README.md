
---

# 🧩 企业微信客服系统（WeCom Customer Service）

基于 **FastAPI + 企业微信客服（微信客服）API + 可插拔 LLM（AI 客服）** 实现。

本项目提供企业微信客服消息接收、同步、AI 自动回复、会话事件处理、cursor 去重、消息发送等完整功能。

---

## 📌 一、功能要点（Features）

### 1. **企业微信回调（Callback）处理**

* 自动解密回调消息（AES-CBC）
* 支持 GET URL 验证
* 支持 POST 消息推送处理（`kf_msg_or_event`）

### 2. **消息同步 sync_msg（增量同步）**

* 维护每个 `open_kfid` 的 cursor
* 支持批量拉取消息（limit 可配）
* 去重（msgid），避免重复回复
* 支持 session enter/out、msg_send_fail 等事件处理

### 3. **会话事件处理（Session Events）**

支持事件类型：

| event_type      | 含义       |
| --------------- | -------- |
| `enter_session` | 用户进入客服会话 |
| `msg_send_fail` | 消息发送失败   |
| …               | 更多事件可扩展  |

并附带自动节流逻辑，防止重复欢迎语。

---

### 4. **AI 客服自动回复（LLM Integration）**

* 解耦在 `llm.py`
* 统一的 `call_ai(user_id, content)` 调用
* 可接入 OpenAI、Moonshot、讯飞星火、DeepSeek 等任意模型

---

### 5. **消息发送 send_msg**

* 支持企业微信官方 `kf/send_msg` 接口
* 文本消息示例已实现，可扩展图片、菜单、文件

---

### 6. **项目模块化拆分**

```
project/
│── main.py               # 程序入口：挂载 router
│── router.py             # 只负责 URL 路由映射
│── callback.py           # 企业微信回调处理逻辑
│── access_token.py       # 企业微信 access_token 缓存
│── sessions.py           # sync_msg 处理 / cursor / 去重 / 会话事件
│── messages.py           # 统一的消息发送函数（send_msg）
│── llm.py                # AI 回复逻辑
│── utils/
│     └── logger.py       # 统一日志
│── config.py             # WeCom 配置（从 .env 读取）
│── .env                  # 项目配置环境变量
└── README.md             # （即本文件）
```

---

## 📌 二、`.env` 配置项（来源 + 用法）

你需要在项目根目录创建 `.env`：

```
WE_COM_CORP_ID=xxxxxx
WE_COM_APP_SECRET=yyyyyy
WE_COM_CALLBACK_TOKEN=abcd1234
WE_COM_ENCODING_AES_KEY=xxxxxxyyyyyzzzzz
SYNC_LIMIT=1000
```

---

### 🧷 `.env` 配置说明 + 官方文档来源

| 配置项                         | 来源                          | 官方文档                                                                                                                 |
|-----------------------------|-----------------------------| -------------------------------------------------------------------------------------------------------------------- |
| **WE_COM_CORP_ID**          | 企业微信后台 → “我的企业” → 企业 ID     | [https://developer.work.weixin.qq.com/document/path/90665](https://developer.work.weixin.qq.com/document/path/90665) |
| **WE_COM_APP_SECRET**       | 后台 → “应用管理” → 自建应用 → Secret | [https://developer.work.weixin.qq.com/document/path/91039](https://developer.work.weixin.qq.com/document/path/91039) |
| **WE_COM_CALLBACK_TOKEN**   | 回调配置页面中设置                   | [https://developer.work.weixin.qq.com/document/path/90236](https://developer.work.weixin.qq.com/document/path/90236) |
| **WE_COM_ENCODING_AES_KEY** | 回调配置页面中生成                   | [https://developer.work.weixin.qq.com/document/path/90236](https://developer.work.weixin.qq.com/document/path/90236) |
| **SYNC_LIMIT**              | sync_msg 拉取条数（1–1000）       | [https://developer.work.weixin.qq.com/document/path/94670](https://developer.work.weixin.qq.com/document/path/94670) |
| **ERROR_CODE**              | 错误码检索                       | [https://developer.work.weixin.qq.com/devtool/query?e=95001](https://developer.work.weixin.qq.com/devtool/query?e=95001) |

---

## 📌 三、`config.py` 配置项解释

```python
from pydantic import BaseSettings

class Settings(BaseSettings):
    WE_COM_CORP_ID: str
    WE_COM_APP_SECRET: str
    WE_COM_CALLBACK_TOKEN: str
    WE_COM_ENCODING_AES_KEY: str

    SYNC_LIMIT: int = 1000   # sync_msg 拉取条数，可设置为 1~1000

    class Config:
        env_file = ".env"

settings = Settings()
```

### 配置项说明

| 变量                        | 说明                               |
| ------------------------- | -------------------------------- |
| `WE_COM_CORP_ID`          | 企业 ID，用于鉴权                       |
| `WE_COM_APP_SECRET`       | 企业微信应用的 Secret，用于获取 access_token |
| `WE_COM_CALLBACK_TOKEN`   | 企业微信回调验签 token                   |
| `WE_COM_ENCODING_AES_KEY` | 企业微信消息加密 Key                     |
| `SYNC_LIMIT`              | 每次 sync_msg 拉取消息数量（建议 500–1000）  |

---

## 📌 四、运行流程说明（回调机制）

### **1. 用户发送消息**

👇
企业微信推送事件：`kf_msg_or_event`（POST）

### **2. callback.py 接收到加密 XML**

👇
AES 解密 → 得到明文 XML

👇
解析出：

* `OpenKfId`
* `Token`（用于 sync_msg）

👇
调用：`fetch_kf_messages(open_kfid, token)`

---

### **3. sync_msg 拉取增量消息**

获得：

```json
{
  "msg_list": [
      {"msgtype": "text", "text": {"content": "你好"}},
      {"msgtype": "event", "event": {"event_type": "enter_session"}}
  ]
}
```

---

### **4. process_sync_msg_list 处理消息批次**

* 文本 → 发给 `call_ai` → send_msg
* enter_session → 打招呼（含节流）
* msg_send_fail → 打日志

---

## 📌 五、项目启动方式

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

---

### 2. 启动 FastAPI

```bash
uvicorn main:app --reload
```

---

### 3. 本地调试企业微信回调

使用：

* **cloudflared tunnel**
* 或 **ngrok**

示例：

```bash
cloudflared tunnel --url http://localhost:8000
```

将生成的公网 HTTPS URL 配置到企业微信：

```
https://xxxxxx.trycloudflare.com/wecom/callback
```

---

## 📌 六、注意事项（必读）

### ✔ sync_msg 的 cursor 必须保存

否则进程重启会导致旧消息重复处理 → 产生多条回复
建议生产环境使用 Redis。

### ✔ enter_session 默认会重复触发

已内置节流处理（5 分钟一次，可调）。

### ✔ 微信客服消息发送可能失败

如遇 `msg_send_fail` → 会在 logs 显示原因。

### ✔ AI 回复逻辑可替换

`llm.py` 暴露统一接口，支持任意模型。


