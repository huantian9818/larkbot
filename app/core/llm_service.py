import json
from openai import OpenAI
from loguru import logger
from app.config.settings import settings


class LLMService:
    def __init__(self):
        if not settings.OPENAI_API_KEY:
            self.client = None
            return
        self.client = OpenAI(
            api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_API_BASE_URL
        )

    def is_available(self):
        return self.client is not None

    async def chat_with_tools(self, messages, mcp_tools, mcp_client):
        """
        AI 推理核心：支持工具发现与执行
        """
        # 1. 将 MCP 工具转换为 OpenAI 格式
        openai_tools = [{
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description,
                "parameters": t.inputSchema
            }
        } for t in mcp_tools]

        # 2. 第一次 AI 调用：判断是否需要执行工具
        response = self.client.chat.completions.create(
            model=settings.OPENAI_API_MODEL,
            messages=messages,
            tools=openai_tools if openai_tools else None
        )

        ai_message = response.choices[0].message

        # 3. 如果 AI 决定调用工具
        if ai_message.tool_calls:
            tool_call = ai_message.tool_calls[0]
            fn_name = tool_call.function.name
            fn_args = json.loads(tool_call.function.arguments)

            logger.info(f"AI 决策调用工具: {fn_name}({fn_args})")

            # 执行 MCP 工具获取结果
            tool_result = await mcp_client.call_tool(fn_name, fn_args)

            # 将工具结果反馈给 AI
            messages.append(ai_message)
            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": str(tool_result)
            })

            # 4. 第二次 AI 调用：总结工具结果
            final_response = self.client.chat.completions.create(
                model=settings.OPENAI_API_MODEL,
                messages=messages
            )
            return final_response.choices[0].message.content

        # 如果不需要工具，直接返回 AI 的回复
        return ai_message.content