import json
import uvicorn
import lark_oapi as lark
from fastapi import FastAPI, Request, Response
from loguru import logger

from app.config.settings import settings
from app.api.lark_client import LarkAPIClient
from app.core.llm_service import LLMService
from app.core.message_service import MessageService

# 1. 初始化 FastAPI 应用
app = FastAPI(title="Lark IT Assistant")

# 2. 初始化核心组件
lark_client = LarkAPIClient(settings.LARK_APP_ID, settings.LARK_APP_SECRET)
llm_service = LLMService()
msg_service = MessageService(lark_client, llm_service)


# 3. 定义消息接收的处理逻辑
async def handle_message_receive(data: lark.im.v1.P2ImMessageReceiveV1):
    """
    当飞书向我们推送消息事件时，会进入此回调
    """
    event_id = data.header.event_id
    msg = data.event.message
    chat_id = msg.chat_id
    sender_id = data.event.sender.sender_id.open_id

    # 解析消息内容 (飞书推送的 content 是 JSON 字符串)
    try:
        content_json = json.loads(msg.content)
        text_content = content_json.get("text", "").strip()
    except Exception as e:
        logger.error(f"解析消息内容失败: {e}")
        return

    logger.info(f"收到消息 [{event_id}] 来自 {sender_id}: {text_content}")

    # 过滤掉机器人自己发的消息，防止无限循环
    if data.event.sender.sender_type == "bot":
        return

    # 调用核心消息服务进行处理 (AI + 指令双模驱动)
    try:
        await msg_service.process(sender_id, text_content, chat_id)
    except Exception as e:
        logger.exception(f"处理消息过程中发生异常: {e}")
        await lark_client.send_text(chat_id, "⚠️ 抱歉，我刚才走神了，请稍后再试。")


# 4. 注册飞书事件分发器
# 这个分发器会自动处理: 1. 验签 2. 解密 3. URL 挑战 (challenge) 4. 回调分发
event_dispatcher = lark.EventDispatcher.builder(
    settings.LARK_VERIFICATION_TOKEN,
    settings.LARK_ENCRYPT_KEY
).register_p2_im_message_receive_v1(handle_message_receive).build()


# 5. 定义 Webhook 路由
@app.post("/webhook")
async def lark_webhook(request: Request):
    """
    飞书事件订阅的统一入口
    """
    # 将 FastAPI 的请求转发给官方 SDK 处理器
    resp = await event_dispatcher.do(await request.body(), request.headers)

    # 返回处理结果给飞书服务器
    return Response(
        content=resp.content,
        status_code=resp.status_code,
        media_type=resp.content_type
    )


if __name__ == "__main__":
    # 启动应用，监听 8000 端口
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)