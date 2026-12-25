import logging
import os
import secrets
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# 确保启动时无论在哪一级目录，都加载正确的 .env 文件
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(BASE_DIR, ".env")
load_dotenv(env_path)

_EPHEMERAL_JWT_SECRET = secrets.token_urlsafe(32)


class Settings(BaseSettings):
    # 数据库配置（兼容旧 SQLite/MySQL 业务库）
    DB_HOST: str = "sqlite"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DB_NAME: str = "auto_bi_dev"
    SQLITE_DB_PATH: str = ""
    AUTH_SQLITE_DB_PATH: str = ""
    CHAT_SQLITE_DB_PATH: str = ""

    # v3 核心存储路径
    DUCKDB_PATH: str = ""
    CHECKPOINT_DB_PATH: str = ""
    TRACE_DB_PATH: str = ""
    GOLDEN_SQL_PATH: str = ""
    SEMANTIC_MODEL_PATH: str = ""

    # 大模型配置
    LLM_API_KEY: str = "your_llm_api_key_here"
    LLM_BASE_URL: str = "https://api.siliconflow.cn/v1"
    LLM_MODEL_NAME: str = "Pro/MiniMaxAI/MiniMax-M2.5"
    LLM_TEMPERATURE: float = 0.1
    LLM_TIMEOUT: int = 60
    LLM_MAX_RETRIES: int = 2

    # 独立 Embedding / Reranker 配置（解耦主 LLM 提供商，避免切换 LLM 时 404）
    EMBEDDING_API_KEY: str = ""
    EMBEDDING_BASE_URL: str = ""
    EMBEDDING_MODEL: str = "BAAI/bge-m3"
    RERANK_API_KEY: str = ""
    RERANK_BASE_URL: str = ""
    RERANK_MODEL: str = "BAAI/bge-reranker-v2-m3"
    RAG_MIN_SCORE: float = 0.35

    # OCR 配置（独立，默认硅基流动 PaddleOCR-VL-1.5）
    OCR_API_KEY: str = ""
    OCR_BASE_URL: str = "https://api.siliconflow.cn/v1"

    # 可选 Langfuse 可观测性配置
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_HOST: str = "https://cloud.langfuse.com"

    # 鉴权密钥（未设置时生成进程内随机密钥并告警，禁止硬编码弱默认密钥）
    JWT_SECRET_KEY: str = ""

    # Agent 安全与执行上限
    SQL_MAX_ROWS: int = 500
    SQL_TIMEOUT_SECONDS: int = 15
    ALLOW_WEB_SEARCH_DEFAULT: bool = False
    SANDBOX_MODE: str = "auto"  # auto | docker | subprocess
    ENABLE_DEMO_SEED: bool = False

    @property
    def jwt_secret(self) -> str:
        val = (self.JWT_SECRET_KEY or "").strip()
        if val and val not in {"please_change_this_jwt_secret_key", "your_jwt_secret_key_here"}:
            return val
        logger.warning("JWT_SECRET_KEY 未配置或为占位符，当前使用进程内临时随机密钥（重启后 Token 会失效）")
        return _EPHEMERAL_JWT_SECRET

    @property
    def database_url(self) -> str:
        """生成旧版业务数据库连接 URL"""
        if self.DB_HOST == "sqlite":
            db_path = self.SQLITE_DB_PATH.strip() or os.path.join(BASE_DIR, f"{self.DB_NAME}.db")
            return f"sqlite:///{os.path.abspath(db_path)}"
        return f"mysql+pymysql://{self.DB_USER}:{self.DB_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

    @property
    def auth_database_url(self) -> str:
        db_path = self.AUTH_SQLITE_DB_PATH.strip() or os.path.join(BASE_DIR, "auth_users.db")
        return f"sqlite:///{os.path.abspath(db_path)}"

    @property
    def chat_database_url(self) -> str:
        db_path = self.CHAT_SQLITE_DB_PATH.strip() or os.path.join(BASE_DIR, "chat_history.db")
        return f"sqlite:///{os.path.abspath(db_path)}"

    @property
    def duckdb_file(self) -> str:
        if self.DUCKDB_PATH.strip():
            return os.path.abspath(self.DUCKDB_PATH.strip())
        return os.path.join(BASE_DIR, "data", "auto_bi.duckdb")

    @property
    def checkpoint_db_file(self) -> str:
        if self.CHECKPOINT_DB_PATH.strip():
            return os.path.abspath(self.CHECKPOINT_DB_PATH.strip())
        return os.path.join(BASE_DIR, "data", "langgraph_checkpoints.db")

    @property
    def trace_db_file(self) -> str:
        if self.TRACE_DB_PATH.strip():
            return os.path.abspath(self.TRACE_DB_PATH.strip())
        return os.path.join(BASE_DIR, "data", "traces.db")

    @property
    def golden_sql_file(self) -> str:
        if self.GOLDEN_SQL_PATH.strip():
            return os.path.abspath(self.GOLDEN_SQL_PATH.strip())
        return os.path.join(BASE_DIR, "data", "golden_sql.json")

    @property
    def semantic_model_file(self) -> str:
        if self.SEMANTIC_MODEL_PATH.strip():
            return os.path.abspath(self.SEMANTIC_MODEL_PATH.strip())
        return os.path.join(BASE_DIR, "semantic", "olist_semantic.yaml")

    @property
    def effective_embedding_config(self) -> tuple[str, str, str]:
        """仅当显式配置 EMBEDDING_* 或主 LLM 为已知支持 Embedding 的 SiliconFlow/OpenAI 时返回"""
        placeholders = {"", "your_api_key_here", "your_llm_api_key_here"}
        key = (self.EMBEDDING_API_KEY or "").strip()
        base = (self.EMBEDDING_BASE_URL or "").strip()
        if key not in placeholders and base:
            return key, base.rstrip("/"), self.EMBEDDING_MODEL
        llm_key = (self.LLM_API_KEY or "").strip()
        llm_base = (self.LLM_BASE_URL or "").strip().rstrip("/")
        if llm_key not in placeholders and ("siliconflow" in llm_base or "api.openai.com" in llm_base):
            return llm_key, llm_base, self.EMBEDDING_MODEL
        return "", "", self.EMBEDDING_MODEL

    @property
    def effective_rerank_config(self) -> tuple[str, str, str]:
        placeholders = {"", "your_api_key_here", "your_llm_api_key_here"}
        key = (self.RERANK_API_KEY or "").strip()
        base = (self.RERANK_BASE_URL or "").strip()
        if key not in placeholders and base:
            return key, base.rstrip("/"), self.RERANK_MODEL
        emb_key, emb_base, _ = self.effective_embedding_config
        if emb_key and "siliconflow" in emb_base:
            return emb_key, emb_base, self.RERANK_MODEL
        return "", "", self.RERANK_MODEL

    class Config:
        env_file = env_path
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()
