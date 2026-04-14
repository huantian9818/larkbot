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
    HISTORY_TTL = 3600  # 1小时过期

    # 触发前缀 (设为空则响应所有私聊/@机器人)
    TRIGGER_PREFIX = "/run"


settings = Settings()