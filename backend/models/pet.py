"""
宠物系统数据模型
只有管理员或被授予 pet_owner 权限的用户才能养宠物
"""
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Index
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from auth_database import AuthBase as Base


class UserPetPermission(Base):
    """用户宠物权限表
    记录哪些用户被授予了养宠物的权限
    """
    __tablename__ = "user_pet_permissions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, index=True, nullable=False)  # 不使用外键，保持与业务库独立
    granted_by = Column(Integer, nullable=False)  # 授予权限的管理员ID
    granted_at = Column(DateTime(timezone=True), server_default=func.now())
    is_active = Column(Boolean, default=True)  # 可以撤销权限

    __table_args__ = (
        Index("idx_user_pet_perm", "user_id", "is_active"),
    )


class Pet(Base):
    """宠物表
    存储用户的宠物信息
    """
    __tablename__ = "pets"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, index=True, nullable=False)
    name = Column(String(50), nullable=False)
    pet_type = Column(String(20), nullable=False, default="pixel_fox")  # pixel_fox, data_cat, algo_dog, neon_bird, crystal_turtle, star_bunny
    evolution = Column(String(20), nullable=False, default="egg")  # egg, baby, juvenile, adult, master

    # 属性值
    level = Column(Integer, default=1)
    experience = Column(Integer, default=0)
    max_experience = Column(Integer, default=100)
    happiness = Column(Integer, default=80)
    energy = Column(Integer, default=100)
    intelligence = Column(Integer, default=10)
    friendship = Column(Integer, default=0)

    # 统计
    total_analyses = Column(Integer, default=0)
    total_feeds = Column(Integer, default=0)
    total_plays = Column(Integer, default=0)

    # 状态
    mood = Column(String(20), default="happy")  # happy, excited, sleepy, hungry, curious, mysterious
    is_sleeping = Column(Boolean, default=False)
    is_legendary = Column(Boolean, default=False)
    owner_title = Column(String(50), default="见习铲屎官")

    # 时间
    birthday = Column(DateTime(timezone=True), server_default=func.now())
    last_interaction = Column(DateTime(timezone=True), nullable=True)
    last_fed = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        Index("idx_pet_user", "user_id"),
    )
