# app/core/message_service.py 简化稳定版

import json
import redis
from loguru import logger
from app.config.settings import settings
# 直接导入你的工具函数，不走复杂的进程通信，这样在同一个 Docker 镜像里最稳定
from app.core.mcp_server import mcp


class MessageService:
    def __init__(self, lark_client, llm_service):
        self.lark_client = lark_client
        self.llm_service = llm_service
        self.redis = redis.Redis(host=settings.REDIS_HOST, port=settings.REDIS_PORT, db=0, decode_responses=True)

    async def process(self, user_id, content, chat_id):
        query = content.strip()

        # 1. 记忆处理
        history_key = f"chat:{chat_id}"
        history = json.loads(self.redis.get(history_key) or "[]")

        # 2. 识别是否触发前缀
        if query.startswith(settings.TRIGGER_PREFIX):
            user_input = query[len(settings.TRIGGER_PREFIX):].strip()
        else:
            user_input = query

        # 3. 这里的工具获取直接从 mcp 实例拿
        # mcp.list_tools() 会返回你在 mcp_server.py 里定义的所有工具
        available_tools = mcp.list_tools()

        # --- 模式 A: 指令直达 ---
        parts = user_input.split()
        first_word = parts[0] if parts else ""

        # 检查是否直接匹配函数名
        tool_names = [t.name for t in available_tools]
        if first_word in tool_names:
            arg_val = user_input[len(first_word):].strip()
            # 直接运行函数
            result = await mcp.call_tool(first_word, {"query": arg_val})
            await self.lark_client.send_text(chat_id, f"【指令直达】\n{result}")
            return

        # --- 模式 B: AI 推理 ---
        messages = [{"role": "system", "content": "你是一个 IT 小助手..."}]
        messages.extend(history)
        messages.append({"role": "user", "content": user_input})

        # 传入工具列表让 AI 选择
        # 注意：这里需要把 mcp 实例也传给 AI 服务，以便 AI 决定后直接调用
        ai_resp = await self.llm_service.chat_with_tools(messages, available_tools, mcp)

        # 保存记忆
        history.append({"role": "user", "content": user_input})
        history.append({"role": "assistant", "content": ai_resp})
        self.redis.setex(history_key, settings.HISTORY_TTL, json.dumps(history[-settings.MAX_HISTORY_LEN:]))

        await self.lark_client.send_text(chat_id, ai_resp)