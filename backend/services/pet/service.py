"""
宠物系统服务层
实现宠物的创建、互动、升级等业务逻辑
"""
import logging
import random
from datetime import datetime
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session

from models.pet import Pet, UserPetPermission
from models.user import User
from services.pet.types import PetType, PetMood, PetEvolution, DataPet, PetStats

logger = logging.getLogger(__name__)


class PetService:
    """宠物服务"""

    @staticmethod
    def has_pet_permission(db: Session, user_id: int) -> bool:
        """检查用户是否有养宠物的权限
        管理员默认有权限，其他用户需要被授权
        """
        # 先检查是否是管理员
        user = db.query(User).filter(User.id == user_id).first()
        if user and user.role == "admin":
            return True

        # 检查是否被授予权限
        perm = db.query(UserPetPermission).filter(
            UserPetPermission.user_id == user_id,
            UserPetPermission.is_active == True
        ).first()
        return perm is not None

    @staticmethod
    def grant_pet_permission(db: Session, user_id: int, granted_by: int) -> bool:
        """管理员授予用户养宠物的权限"""
        # 检查授予者是否是管理员
        admin = db.query(User).filter(User.id == granted_by).first()
        if not admin or admin.role != "admin":
            return False

        # 检查是否已有权限
        existing = db.query(UserPetPermission).filter(
            UserPetPermission.user_id == user_id
        ).first()

        if existing:
            existing.is_active = True
            existing.granted_by = granted_by
        else:
            perm = UserPetPermission(user_id=user_id, granted_by=granted_by, is_active=True)
            db.add(perm)

        db.commit()
        return True

    @staticmethod
    def revoke_pet_permission(db: Session, user_id: int) -> bool:
        """管理员撤销用户养宠物的权限"""
        perm = db.query(UserPetPermission).filter(
            UserPetPermission.user_id == user_id
        ).first()
        if perm:
            perm.is_active = False
            db.commit()
            return True
        return False

    @staticmethod
    def get_all_pet_permissions(db: Session) -> list:
        """获取所有宠物权限列表（管理员用）"""
        perms = db.query(UserPetPermission).all()
        result = []
        for perm in perms:
            user = db.query(User).filter(User.id == perm.user_id).first()
            granted_by_user = db.query(User).filter(User.id == perm.granted_by).first()
            result.append({
                "id": perm.id,
                "user_id": perm.user_id,
                "username": user.username if user else "未知用户",
                "granted_by": perm.granted_by,
                "granted_by_username": granted_by_user.username if granted_by_user else "未知",
                "granted_at": perm.granted_at.isoformat() if perm.granted_at else None,
                "is_active": perm.is_active,
            })
        return result

    @staticmethod
    def get_user_pet(db: Session, user_id: int) -> Optional[DataPet]:
        """获取用户的宠物"""
        pet_db = db.query(Pet).filter(Pet.user_id == user_id).first()
        if not pet_db:
            return None

        # 转换为 DataPet 对象
        stats = PetStats(
            level=pet_db.level,
            experience=pet_db.experience,
            max_experience=pet_db.max_experience,
            happiness=pet_db.happiness,
            energy=pet_db.energy,
            intelligence=pet_db.intelligence,
            friendship=pet_db.friendship,
            total_analyses=pet_db.total_analyses,
            total_feeds=pet_db.total_feeds,
            total_plays=pet_db.total_plays,
        )

        pet = DataPet(
            user_id=pet_db.user_id,
            name=pet_db.name,
            pet_type=PetType(pet_db.pet_type),
            evolution=PetEvolution(pet_db.evolution),
            stats=stats,
            mood=PetMood(pet_db.mood),
            is_sleeping=pet_db.is_sleeping,
            is_legendary=pet_db.is_legendary,
            owner_title=pet_db.owner_title,
        )

        # 手动设置时间字段
        pet.birthday = pet_db.birthday
        pet.last_interaction = pet_db.last_interaction
        pet.last_fed = pet_db.last_fed

        return pet

    @staticmethod
    def _save_pet_to_db(db: Session, pet: DataPet):
        """将 DataPet 对象保存到数据库"""
        pet_db = db.query(Pet).filter(Pet.user_id == pet.user_id).first()
        if not pet_db:
            pet_db = Pet(user_id=pet.user_id)

        pet_db.name = pet.name
        pet_db.pet_type = pet.pet_type.value
        pet_db.evolution = pet.evolution.value
        pet_db.level = pet.stats.level
        pet_db.experience = pet.stats.experience
        pet_db.max_experience = pet.stats.max_experience
        pet_db.happiness = pet.stats.happiness
        pet_db.energy = pet.stats.energy
        pet_db.intelligence = pet.stats.intelligence
        pet_db.friendship = pet.stats.friendship
        pet_db.total_analyses = pet.stats.total_analyses
        pet_db.total_feeds = pet.stats.total_feeds
        pet_db.total_plays = pet.stats.total_plays
        pet_db.mood = pet.mood.value
        pet_db.is_sleeping = pet.is_sleeping
        pet_db.is_legendary = pet.is_legendary
        pet_db.owner_title = pet.owner_title
        pet_db.last_interaction = pet.last_interaction
        pet_db.last_fed = pet.last_fed
        pet_db.updated_at = datetime.now()

        db.add(pet_db)
        db.commit()
        db.refresh(pet_db)
        return pet_db

    @staticmethod
    def create_pet(db: Session, user_id: int, name: str, pet_type: PetType = PetType.PIXEL_FOX) -> DataPet:
        """为用户创建新宠物"""
        # 检查是否已有宠物
        existing = db.query(Pet).filter(Pet.user_id == user_id).first()
        if existing:
            raise ValueError("您已经有一只宠物了，不能再创建新的")

        pet = DataPet(
            user_id=user_id,
            name=name,
            pet_type=pet_type,
            evolution=PetEvolution.EGG,
        )

        PetService._save_pet_to_db(db, pet)
        logger.info(f"用户 {user_id} 创建了新宠物: {name} ({pet_type.value})")
        return pet

    @staticmethod
    def feed_pet(db: Session, user_id: int) -> Dict[str, Any]:
        """喂食宠物"""
        pet = PetService.get_user_pet(db, user_id)
        if not pet:
            return {"success": False, "message": "您还没有宠物，先去领养一只吧！"}

        result = pet.feed()
        PetService._save_pet_to_db(db, pet)
        logger.info(f"用户 {user_id} 喂食了宠物 {pet.name}")
        return result

    @staticmethod
    def pet_pet(db: Session, user_id: int) -> Dict[str, Any]:
        """抚摸宠物"""
        pet = PetService.get_user_pet(db, user_id)
        if not pet:
            return {"success": False, "message": "您还没有宠物，先去领养一只吧！"}

        result = pet.pet()
        PetService._save_pet_to_db(db, pet)
        return result

    @staticmethod
    def play_with_pet(db: Session, user_id: int) -> Dict[str, Any]:
        """和宠物玩耍"""
        pet = PetService.get_user_pet(db, user_id)
        if not pet:
            return {"success": False, "message": "您还没有宠物，先去领养一只吧！"}

        result = pet.play()
        PetService._save_pet_to_db(db, pet)
        logger.info(f"用户 {user_id} 和宠物 {pet.name} 玩耍")
        return result

    @staticmethod
    def on_analysis_complete(db: Session, user_id: int, success: bool = True) -> Dict[str, Any]:
        """分析完成后更新宠物状态"""
        pet = PetService.get_user_pet(db, user_id)
        if not pet:
            return {"success": False, "message": "无宠物"}

        result = pet.on_analysis_complete(success)
        PetService._save_pet_to_db(db, pet)
        return result

    @staticmethod
    def get_analysis_bonus(db: Session, user_id: int) -> float:
        """获取宠物带来的分析加成"""
        pet = PetService.get_user_pet(db, user_id)
        if not pet:
            return 1.0
        return pet.get_analysis_bonus()

    @staticmethod
    def max_level_pet(db: Session, user_id: int) -> bool:
        """管理员：将用户宠物直接升级到满级传说形态"""
        pet_db = db.query(Pet).filter(Pet.user_id == user_id).first()
        if not pet_db:
            return False

        # 满级：大师形态，100级，全属性满
        pet_db.level = 100
        pet_db.experience = 0
        pet_db.max_experience = 999999
        pet_db.happiness = 100
        pet_db.energy = 100
        pet_db.intelligence = 999
        pet_db.friendship = 9999
        pet_db.total_analyses = 888
        pet_db.total_feeds = 666
        pet_db.total_plays = 999
        pet_db.evolution = "master"
        pet_db.is_legendary = True
        pet_db.owner_title = "传说铲屎官"
        pet_db.mood = "excited"

        db.commit()
        return True


# 单例实例
pet_service = PetService()
