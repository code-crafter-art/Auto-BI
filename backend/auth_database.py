import logging

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

from config import settings

logger = logging.getLogger(__name__)

# 独立用户登录数据库：只存放 users 等认证相关表，避免业务库重建导致账号丢失
try:
    auth_engine = create_engine(
        settings.auth_database_url,
        pool_pre_ping=True,
        pool_recycle=3600,
        connect_args={"check_same_thread": False},
        echo=False,
    )
    AuthSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=auth_engine)
except Exception as e:
    logger.error(f"用户登录数据库连接引擎创建失败: {e}")
    raise

AuthBase = declarative_base()


def get_auth_db():
    """获取用户登录数据库会话的依赖函数"""
    db = AuthSessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_auth_db():
    """初始化用户登录数据库表（包括宠物系统）"""
    import models.user
    import models.pet

    AuthBase.metadata.create_all(bind=auth_engine)
    logger.info("用户登录数据库表（含宠物系统）初始化完成")


def migrate_users_from_business_db_if_needed():
    """
    首次启用独立登录库时，从旧业务库 users 表迁移现有账号。

    只在 auth_users.db 的 users 表为空时迁移，避免覆盖独立登录库中的真实账号。
    """
    if not inspect(auth_engine).has_table("users"):
        logger.warning("用户登录数据库中未找到 users 表，跳过账号迁移")
        return

    with auth_engine.connect() as conn:
        target_count = conn.execute(text("SELECT COUNT(*) FROM users")).scalar() or 0
    if target_count > 0:
        logger.info(f"用户登录数据库已有 {target_count} 个账号，跳过账号迁移")
        return

    from database import engine as business_engine

    if not inspect(business_engine).has_table("users"):
        logger.warning("业务数据库中未找到旧 users 表，跳过账号迁移")
        return

    columns = [
        "id",
        "username",
        "nickname",
        "email",
        "phone",
        "avatar_url",
        "bio",
        "role",
        "hashed_password",
        "plain_password",
        "is_active",
        "last_login",
        "created_at",
    ]
    column_list = ", ".join(columns)
    placeholders = ", ".join(f":{col}" for col in columns)

    with business_engine.connect() as conn:
        rows = [
            dict(row._mapping)
            for row in conn.execute(text(f"SELECT {column_list} FROM users ORDER BY id"))
        ]

    if not rows:
        logger.info("业务数据库旧 users 表为空，无需迁移账号")
        return

    with auth_engine.begin() as conn:
        conn.execute(
            text(f"INSERT INTO users ({column_list}) VALUES ({placeholders})"),
            rows,
        )

    logger.info(f"已从业务数据库迁移 {len(rows)} 个账号到独立用户登录数据库")
