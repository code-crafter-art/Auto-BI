import logging
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

from config import settings

logger = logging.getLogger(__name__)

# 创建 SQLAlchemy 引擎
try:
    engine = create_engine(
        settings.database_url,
        pool_pre_ping=True,      # 每次连接前测试连接是否存活
        pool_recycle=3600,       # 1小时回收连接
        echo=False               # 开发环境下可以设为 True 打印 SQL
    )
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
except Exception as e:
    logger.error(f"数据库连接引擎创建失败: {e}")
    raise

# 定义 SQLAlchemy 声明性基类
Base = declarative_base()

def get_db():
    """获取数据库会话的依赖函数"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    """初始化数据库表（一般通过 alembic 迁移，这里保留简单的建表入口）"""
    import models.olist_ecommerce
    import models.user
    Base.metadata.create_all(bind=engine)
    logger.info("数据库表初始化完成")
