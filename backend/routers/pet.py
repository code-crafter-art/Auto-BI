"""
宠物系统 API 路由
权限规则：
- 管理员默认拥有宠物权限，可以给其他用户授权/撤销权限
- 普通用户需要被管理员授权后才能养宠物
"""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from auth_database import get_auth_db as get_db
from models.user import User
from routers.auth import get_user_from_token, require_admin
from services.pet import pet_service, PetType, PetEvolution, PetMood

router = APIRouter(prefix="/api/pet", tags=["宠物系统"])


# ============ Schemas ============

class PetCreateRequest(BaseModel):
    """创建宠物请求"""
    name: str = Field(..., min_length=1, max_length=20, description="宠物名称")
    pet_type: str = Field(default="pixel_fox", description="宠物类型: pixel_fox | data_cat | algo_dog | neon_bird | crystal_turtle | star_bunny")


class PetActionRequest(BaseModel):
    """宠物互动请求"""
    action: str = Field(..., description="互动类型: feed | pet | play")


class GrantPermissionRequest(BaseModel):
    """授予权限请求"""
    user_id: int = Field(..., description="目标用户ID")


class PetPermissionResponse(BaseModel):
    """权限状态响应"""
    has_permission: bool
    is_admin: bool
    reason: str


class PetResponse(BaseModel):
    """宠物信息响应"""
    user_id: int
    name: str
    pet_type: str
    pet_type_name: str
    evolution: str
    evolution_name: str
    emoji: str
    mood: str
    mood_emoji: str
    level: int
    experience: int
    max_experience: int
    happiness: int
    energy: int
    intelligence: int
    friendship: int
    total_analyses: int
    total_feeds: int
    total_plays: int
    birthday: str
    is_legendary: bool
    owner_title: str
    is_sleeping: bool
    analysis_bonus: float


class PetActionResponse(BaseModel):
    """宠物互动响应"""
    success: bool
    message: str
    energy_gained: Optional[int] = None
    happiness_gained: Optional[int] = None
    energy_used: Optional[int] = None
    leveled_up: Optional[bool] = None
    special_event: Optional[str] = None
    pet: Optional[PetResponse] = None


# ============ Helper ============

def require_pet_permission(
    current_user: User = Depends(get_user_from_token),
    db: Session = Depends(get_db),
) -> User:
    """要求用户有养宠物的权限"""
    if not pet_service.has_pet_permission(db, current_user.id):
        raise HTTPException(
            status_code=403,
            detail="您还没有养宠物的权限，请联系管理员授权"
        )
    return current_user


def get_pet_response(pet) -> PetResponse:
    """转换宠物对象为响应格式"""
    type_names = {
        "pixel_fox": "数据狐",
        "data_cat": "分析猫",
        "algo_dog": "算法狗",
        "neon_bird": "可视化鸟",
        "crystal_turtle": "洞察龟",
        "star_bunny": "统计兔",
    }
    evolution_names = {
        "egg": "神秘数据蛋",
        "baby": "幼年期",
        "juvenile": "成长期",
        "adult": "成熟期",
        "master": "大师形态",
    }

    return PetResponse(
        user_id=pet.user_id,
        name=pet.name,
        pet_type=pet.pet_type.value,
        pet_type_name=type_names.get(pet.pet_type.value, "未知精灵"),
        evolution=pet.evolution.value,
        evolution_name=evolution_names.get(pet.evolution.value, "未知形态"),
        emoji=pet.get_display_emoji(),
        mood=pet.mood.value,
        mood_emoji=pet.get_mood_emoji(),
        level=pet.stats.level,
        experience=pet.stats.experience,
        max_experience=pet.stats.max_experience,
        happiness=pet.stats.happiness,
        energy=pet.stats.energy,
        intelligence=pet.stats.intelligence,
        friendship=pet.stats.friendship,
        total_analyses=pet.stats.total_analyses,
        total_feeds=pet.stats.total_feeds,
        total_plays=pet.stats.total_plays,
        birthday=pet.birthday.isoformat() if pet.birthday else "",
        is_legendary=pet.is_legendary,
        owner_title=pet.owner_title,
        is_sleeping=pet.is_sleeping,
        analysis_bonus=pet.get_analysis_bonus(),
    )


# ============ Permission Routes ============

@router.get("/permission", response_model=PetPermissionResponse)
def check_permission(
    current_user: User = Depends(get_user_from_token),
    db: Session = Depends(get_db),
):
    """检查当前用户是否有养宠物的权限"""
    is_admin = current_user.role == "admin"
    has_perm = pet_service.has_pet_permission(db, current_user.id)

    if is_admin:
        reason = "您是管理员，默认拥有宠物权限"
    elif has_perm:
        reason = "您已被授予宠物权限"
    else:
        reason = "您还没有宠物权限，请联系管理员授权"

    return PetPermissionResponse(
        has_permission=has_perm,
        is_admin=is_admin,
        reason=reason,
    )


@router.post("/admin/grant")
def grant_permission(
    req: GrantPermissionRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """管理员授予用户养宠物的权限"""
    # 检查目标用户是否存在
    target_user = db.query(User).filter(User.id == req.user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="目标用户不存在")

    if target_user.role == "admin":
        raise HTTPException(status_code=400, detail="管理员默认拥有宠物权限，无需授权")

    success = pet_service.grant_pet_permission(db, req.user_id, admin.id)
    if success:
        return {
            "success": True,
            "message": f"已成功授予用户 {target_user.username} 养宠物的权限"
        }
    raise HTTPException(status_code=500, detail="授权失败")


@router.post("/admin/revoke")
def revoke_permission(
    req: GrantPermissionRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """管理员撤销用户养宠物的权限"""
    target_user = db.query(User).filter(User.id == req.user_id).first()
    if target_user and target_user.role == "admin":
        raise HTTPException(status_code=400, detail="不能撤销管理员的宠物权限")

    success = pet_service.revoke_pet_permission(db, req.user_id)
    if success:
        return {
            "success": True,
            "message": f"已成功撤销用户 {target_user.username if target_user else req.user_id} 的宠物权限"
        }
    raise HTTPException(status_code=404, detail="该用户没有宠物权限")


@router.get("/admin/permissions")
def list_permissions(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """管理员查看所有宠物权限列表"""
    permissions = pet_service.get_all_pet_permissions(db)
    return {
        "success": True,
        "permissions": permissions,
    }


# ============ Pet Routes ============

@router.get("/my", response_model=PetResponse)
def get_my_pet(
    current_user: User = Depends(require_pet_permission),
    db: Session = Depends(get_db),
):
    """获取当前用户的宠物信息"""
    pet = pet_service.get_user_pet(db, current_user.id)
    if not pet:
        raise HTTPException(status_code=404, detail="您还没有宠物，快去领养一只吧！")
    return get_pet_response(pet)


@router.get("/admin/user/{user_id}", response_model=PetResponse)
def get_user_pet_admin(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """管理员查看指定用户的宠物详情"""
    pet = pet_service.get_user_pet(db, user_id)
    if not pet:
        raise HTTPException(status_code=404, detail="该用户还没有宠物")
    return get_pet_response(pet)


@router.post("/adopt", response_model=PetResponse)
def adopt_pet(
    req: PetCreateRequest,
    current_user: User = Depends(require_pet_permission),
    db: Session = Depends(get_db),
):
    """领养新宠物"""
    # 验证宠物类型
    valid_types = [t.value for t in PetType]
    if req.pet_type not in valid_types:
        raise HTTPException(status_code=400, detail=f"无效的宠物类型，可选值: {', '.join(valid_types)}")

    try:
        pet = pet_service.create_pet(
            db,
            user_id=current_user.id,
            name=req.name.strip(),
            pet_type=PetType(req.pet_type),
        )
        return get_pet_response(pet)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/action", response_model=PetActionResponse)
def pet_action(
    req: PetActionRequest,
    current_user: User = Depends(require_pet_permission),
    db: Session = Depends(get_db),
):
    """与宠物互动"""
    action = req.action.lower()

    if action == "feed":
        result = pet_service.feed_pet(db, current_user.id)
    elif action == "pet":
        result = pet_service.pet_pet(db, current_user.id)
    elif action == "play":
        result = pet_service.play_with_pet(db, current_user.id)
    else:
        raise HTTPException(status_code=400, detail="无效的互动类型，可选值: feed | pet | play")

    # 返回更新后的宠物信息
    pet = pet_service.get_user_pet(db, current_user.id)
    if pet:
        result["pet"] = get_pet_response(pet)

    return PetActionResponse(**result)


@router.get("/types")
def get_pet_types():
    """获取所有可选的宠物类型"""
    type_info = [
        {"type": "pixel_fox", "name": "数据狐", "emoji": "🦊", "desc": "数据库优化精灵，擅长SQL查询"},
        {"type": "data_cat", "name": "分析猫", "emoji": "🐱", "desc": "数据分析小能手，擅长数据洞察"},
        {"type": "algo_dog", "name": "算法狗", "emoji": "🐕", "desc": "模型训练专家，擅长机器学习"},
        {"type": "neon_bird", "name": "可视化鸟", "emoji": "🐦", "desc": "可视化大师，擅长图表设计"},
        {"type": "crystal_turtle", "name": "洞察龟", "emoji": "🐢", "desc": "数据洞察专家，擅长深度分析"},
        {"type": "star_bunny", "name": "统计兔", "emoji": "🐰", "desc": "统计学专家，擅长数据统计"},
    ]
    return {
        "success": True,
        "types": type_info,
    }


@router.post("/admin/max-level")
def max_level_pet(
    req: GrantPermissionRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """管理员：将用户宠物直接升级到满级传说形态（一键开挂）"""
    success = pet_service.max_level_pet(db, req.user_id)
    if success:
        return {
            "success": True,
            "message": "🌟 恭喜！宠物已升级为满级传说形态！",
        }
    return {
        "success": False,
        "message": "该用户还没有宠物，请先领养一只宠物",
    }
