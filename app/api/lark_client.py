import lark_oapi as lark
import json
from loguru import logger


class LarkAPIClient:
    """封装飞书官方 SDK 的常用操作"""

    def __init__(self, app_id, app_secret):
        # 创建飞书客户端
        self.client = lark.Client.builder() \
            .app_id(app_id) \
            .app_secret(app_secret) \
            .build()

    async def send_text(self, chat_id, text):
        """发送文本消息给指定会话"""
        # 飞书文本消息必须封装在 {"text": "..."} 的 JSON 中
        content = json.dumps({"text": text})

        request = lark.im.v1.CreateMessageRequest.builder() \
            .receive_id_type("chat_id") \
            .request_body(lark.im.v1.CreateMessageRequestBody.builder()
                          .receive_id(chat_id)
                          .msg_type("text")
                          .content(content)
                          .build()) \
            .build()

        # 使用异步方式发送
        response = await self.client.im.v1.message.acreate(request)

        if not response.success():
            logger.error(f"发送飞书消息失败: code={response.code}, msg={response.msg}")
            return False
        return True