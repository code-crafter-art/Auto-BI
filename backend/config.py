import os
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

# 确保启动时无论在哪一级目录，都加载正确的 .env 文件
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(BASE_DIR, ".env")
load_dotenv(env_path)


class Settings(BaseSettings):
    # 数据库配置
    DB_HOST: str = "sqlite"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = "your_db_password_here"
    DB_NAME: str = "auto_bi_dev"
    # SQLite 文件路径。为空时固定到 backend 目录，避免从不同 cwd 启动时创建不同数据库。
    SQLITE_DB_PATH: str = ""
    # 用户登录数据库路径。为空时固定到 backend/auth_users.db，避免业务库重建导致账号丢失。
    AUTH_SQLITE_DB_PATH: str = ""
    # 聊天历史数据库路径。为空时固定到 backend/chat_history.db，避免污染业务库或认证库。
    CHAT_SQLITE_DB_PATH: str = ""

    # 大模型配置
    LLM_API_KEY: str = "your_llm_api_key_here"
    LLM_BASE_URL: str = "https://api.deepseek.com"
    LLM_MODEL_NAME: str = "deepseek-v4-flash"

    # OCR 配置（独立，保持硅基流动；DeepSeek 官方无 OCR 模型）
    OCR_API_KEY: str = ""
    OCR_BASE_URL: str = "https://api.siliconflow.cn/v1"

    @property
    def database_url(self) -> str:
        """生成业务数据库连接 URL"""
        if self.DB_HOST == "sqlite":
            db_path = self.SQLITE_DB_PATH.strip() or os.path.join(BASE_DIR, f"{self.DB_NAME}.db")
            return f"sqlite:///{os.path.abspath(db_path)}"
        return f"mysql+pymysql://{self.DB_USER}:{self.DB_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

    @property
    def auth_database_url(self) -> str:
        """生成用户登录数据库连接 URL（独立于业务库）"""
        db_path = self.AUTH_SQLITE_DB_PATH.strip() or os.path.join(BASE_DIR, "auth_users.db")
        return f"sqlite:///{os.path.abspath(db_path)}"

    @property
    def chat_database_url(self) -> str:
        """生成聊天历史数据库连接 URL（独立于业务库和登录库）"""
        db_path = self.CHAT_SQLITE_DB_PATH.strip() or os.path.join(BASE_DIR, "chat_history.db")
        return f"sqlite:///{os.path.abspath(db_path)}"

    class Config:
        env_file = env_path
        env_file_encoding = "utf-8"
        extra = "ignore"  # 允许 .env 中有非 Settings 字段（如 JWT_SECRET_KEY）


settings = Settings()
