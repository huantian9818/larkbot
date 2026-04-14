import json
import redis
from loguru import logger
from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport
from app.config.settings import settings


class MessageService:
    def __init__(self, lark_client, llm_service):
        self.lark_client = lark_client
        self.llm_service = llm_service
        # 使用 Redis 存储记忆
        self.redis = redis.Redis(host=settings.REDIS_HOST, port=settings.REDIS_PORT, db=0, decode_responses=True)
        # 启动 MCP 客户端（连接本地技能库）
        self.mcp_transport = PythonStdioTransport("app/core/mcp_server.py")

    async def process(self, user_id, content, chat_id):
        # 1. 记忆读取
        history_key = f"chat:{chat_id}"
        history = json.loads(self.redis.get(history_key) or "[]")

        # 2. 双模逻辑：尝试指令直达 (保底)
        query = content.strip()
        if query.startswith(settings.TRIGGER_PREFIX):
            clean_query = query[len(settings.TRIGGER_PREFIX):].strip()
        else:
            clean_query = query

        async with Client(self.mcp_transport) as mcp_client:
            tools = await mcp_client.list_tools()
            tool_names = [t.name for t in tools]

            # 模式 A: 如果第一个词直接匹配工具名，跳过 AI
            first_word = clean_query.split()[0] if clean_query else ""
            if first_word in tool_names:
                logger.info(f"指令直达: {first_word}")
                # 简单解析：假设后面跟的是第一个参数
                arg_val = clean_query[len(first_word):].strip()
                result = await mcp_client.call_tool(first_word, {"query": arg_val})
                await self.lark_client.send_text(chat_id, f"【指令直达】\n{result}")
                return

            # 模式 B: AI 推理 (带记忆)
            if not self.llm_service.is_available():
                await self.lark_client.send_text(chat_id, "AI 暂时离线，请使用固定指令。")
                return

            # 构建上下文
            messages = [{"role": "system", "content": "你是一个 IT 小助手，可以查手册也可以执行重置等操作。"}]
            messages.extend(history)
            messages.append({"role": "user", "content": clean_query})

            # AI 决策并调用工具
            ai_resp = await self.llm_service.chat_with_tools(messages, tools, mcp_client)

            # 更新记忆并存储
            history.append({"role": "user", "content": clean_query})
            history.append({"role": "assistant", "content": ai_resp})
            history = history[-settings.MAX_HISTORY_LEN:]  # 滑动窗口裁剪
            self.redis.setex(history_key, settings.HISTORY_TTL, json.dumps(history))

            # 发送结果
            await self.lark_client.send_text(chat_id, ai_resp)