import logging

from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

from config import settings

logger = logging.getLogger(__name__)

# 独立聊天历史数据库：只存放会话和消息，避免污染业务库或登录库
try:
    chat_engine = create_engine(
        settings.chat_database_url,
        pool_pre_ping=True,
        pool_recycle=3600,
        connect_args={"check_same_thread": False},
        echo=False,
    )
    ChatSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
        bind=chat_engine,
    )
except Exception as e:
    logger.error(f"聊天历史数据库连接引擎创建失败: {e}")
    raise

ChatBase = declarative_base()


def get_chat_db():
    """获取聊天历史数据库会话的依赖函数"""
    db = ChatSessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_chat_db():
    """初始化聊天历史数据库表"""
    import models.chat

    ChatBase.metadata.create_all(bind=chat_engine)
    logger.info("聊天历史数据库表初始化完成")
