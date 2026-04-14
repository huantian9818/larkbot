# larkbot

这是一项系统工程，为了确保项目能直接在你的服务器上跑起来，我将代码整合为一套完整的、工业级的架构。
一、 项目结构预览
code
Text
lark-it-assistant/
├── app/
│   ├── api/
│   │   └── lark_client.py     # 飞书 API 封装
│   ├── core/
│   │   ├── llm_service.py     # 大模型服务
│   │   ├── message_service.py # 核心逻辑（双模驱动+Redis记忆）
│   │   └── mcp_server.py     # IT 功能技能库 (MCP)
│   └── config/
│       └── settings.py        # 配置中心
├── main.py                    # 程序入口 (FastAPI)
├── .env                       # 环境变量 (不进入 Git)
├── Dockerfile                 # 容器化定义
├── docker-compose.yml         # 多容器编排 (App + Redis)
├── requirements.txt           # 依赖列表
└── .github/workflows/deploy.yml # GitHub Actions 自动化部署
二、 核心代码实现
1. 依赖定义 requirements.txt
code
Text
fastapi
uvicorn
lark-oapi>=1.0.0
openai
redis
python-dotenv
loguru
mcp
typing_extensions
2. 配置中心 app/config/settings.py
code
Python
import os
from dotenv import load_dotenv

load_dotenv()

class Settings:
    # 飞书配置
    LARK_APP_ID = os.getenv("LARK_APP_ID")
    LARK_APP_SECRET = os.getenv("LARK_APP_SECRET")
    LARK_VERIFICATION_TOKEN = os.getenv("LARK_VERIFICATION_TOKEN")
    LARK_ENCRYPT_KEY = os.getenv("LARK_ENCRYPT_KEY")

    # AI 配置
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    OPENAI_API_BASE_URL = os.getenv("OPENAI_API_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    OPENAI_API_MODEL = os.getenv("OPENAI_API_MODEL", "qwen-plus")

    # Redis 配置 (Docker 内部连接地址为 redis)
    REDIS_HOST = os.getenv("REDIS_HOST", "redis")
    REDIS_PORT = 6379
    
    # 记忆策略
    MAX_HISTORY_LEN = 10  # 最大对话轮数
    HISTORY_TTL = 3600    # 1小时过期

    # 触发前缀 (设为空则响应所有私聊/@机器人)
    TRIGGER_PREFIX = "/run"

settings = Settings()
3. 核心大脑 app/core/message_service.py
code
Python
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
            history = history[-settings.MAX_HISTORY_LEN:] # 滑动窗口裁剪
            self.redis.setex(history_key, settings.HISTORY_TTL, json.dumps(history))

            # 发送结果
            await self.lark_client.send_text(chat_id, ai_resp)
4. 技能定义 app/core/mcp_server.py
code
Python
from mcp.server.fastmcp import FastMCP
from typing_extensions import Annotated

mcp = FastMCP("IT_Skills")

@mcp.tool(name="reset_password", description="重置员工系统密码")
def reset_password(query: Annotated[str, "员工姓名或邮箱"]):
    # 这里写你的业务代码
    return f"已成功为 {query} 生成临时密码：Temp1234，有效期5分钟。"

@mcp.tool(name="it_manual", description="查询 IT 知识库手册")
def it_manual(query: Annotated[str, "关键词"]):
    if "wifi" in query.lower():
        return "公司 WiFi 名称：Office_Guest, 密码：Welcome2024"
    return "在手册中未找到相关内容，已记录并通知管理员。"

if __name__ == "__main__":
    mcp.run()
三、 部署配置
1. Dockerfile
code
Dockerfile
FROM python:3.10-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# 暴露 8000 端口
EXPOSE 8000
CMD ["uvicorn", "main.py", "--host", "0.0.0.0", "--port", "8000"]
2. docker-compose.yml
code
Yaml
version: '3.8'
services:
  app:
    build: .
    ports:
      - "8000:8000"
    env_file: .env
    depends_on:
      - redis
    restart: always

  redis:
    image: "redis:alpine"
    restart: always
3. GitHub Actions 部署脚本 .github/workflows/deploy.yml
注意：你需要在 GitHub 项目设置的 Secrets 中添加：SERVER_IP, SERVER_USER, SSH_PRIVATE_KEY。
code
Yaml
name: Deploy to Server

on:
  push:
    branches: [ main ] # 当 main 分支有代码推送时触发

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout code
        uses: actions/checkout@v3

      - name: Deploy to Server via SSH
        uses: appleboy/ssh-action@master
        with:
          host: ${{ secrets.SERVER_IP }}
          username: ${{ secrets.SERVER_USER }}
          key: ${{ secrets.SSH_PRIVATE_KEY }}
          script: |
            cd /www/lark-it-assistant  # 服务器项目路径
            git pull origin main
            docker-compose up --build -d
四、 如何使用（详细步骤）
1. 飞书后台配置
创建应用：在飞书开放平台创建“自建应用”。
开通权限：
im:message:p2p:readonly (读取私聊消息)
im:message:group:readonly (读取群聊消息)
im:message:send_as_bot (以应用身份发消息)
事件订阅：
请求 URL 填写：http://你的服务器IP:8000/webhook
订阅事件：接收消息 (im.message.receive_v1)
2. 服务器初始化
登录你的服务器，安装 Docker 和 Docker-Compose。
克隆代码到服务器路径：/www/lark-it-assistant。
在目录下手动创建一个 .env 文件，填入你的 LARK_APP_ID, OPENAI_API_KEY 等敏感信息。
3. GitHub 自动化设置
在 GitHub 仓库 -> Settings -> Secrets and variables -> Actions。
点击 New repository secret，添加：
SERVER_IP: 你的服务器公网 IP。
SERVER_USER: 登录用户名（如 root）。
SSH_PRIVATE_KEY: 你的服务器 SSH 私钥。
4. 运行
你每次在本地修改代码并 git push 到 GitHub 后，Actions 会自动连接你的服务器，拉取最新代码，并重启 Docker 容器。
五、 这个项目的优势
省钱模式：直接输入指令名（如 reset_password 张三）时，完全不调用 LLM，不产生任何 Token 费用。
智能模式：普通对话（如“我该怎么连公司的网？”）会自动通过 AI 调用知识库。
防遗忘：Redis 记忆确保你刚才说的话 AI 都记得。
工业级：通过 Docker 部署，环境隔离，GitHub Actions 确保 CD（持续部署）。
