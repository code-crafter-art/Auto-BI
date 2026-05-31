import os
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

# 确保启动时无论在哪一级目录，都加载正确的 .env 文件
env_path = os.path.join(os.path.dirname(__file__), '.env')
load_dotenv(env_path)

class Settings(BaseSettings):
    # 数据库配置
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = "your_db_password_here"
    DB_NAME: str = "auto_bi_dev"

    # 大模型配置
    LLM_API_KEY: str = "your_llm_api_key_here"
    LLM_BASE_URL: str = "https://api.siliconflow.cn/v1"
    LLM_MODEL_NAME: str = "deepseek-ai/DeepSeek-V4-Flash"

    @property
    def database_url(self) -> str:
        """生成 SQLAlchemy 数据库连接 URL"""
        if self.DB_HOST == "sqlite":
             # 方便本地无 MySQL 环境下快速测试
             return f"sqlite:///./{self.DB_NAME}.db"
        return f"mysql+pymysql://{self.DB_USER}:{self.DB_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

    class Config:
        env_file = ".env"
        env_file_encoding = 'utf-8'

settings = Settings()
