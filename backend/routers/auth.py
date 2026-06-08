import os
import uuid
import base64
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from auth_database import get_auth_db as get_db
from models.user import User
import bcrypt
import jwt
from datetime import datetime, timedelta

router = APIRouter(prefix="/api/auth", tags=["认证"])

# JWT 签名密钥 — 优先从环境变量读取，默认用于开发环境
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "please_change_this_jwt_secret_key")
ALGORITHM = "HS256"

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static", "avatars")
os.makedirs(UPLOAD_DIR, exist_ok=True)


# ──────────── Schemas ────────────

class UserCreate(BaseModel):
    username: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class UserResponse(BaseModel):
    id: int
    username: str
    nickname: str | None = None
    email: str | None = None
    phone: str | None = None
    avatar_url: str | None = None
    bio: str | None = None
    role: str = "user"
    is_active: bool
    last_login: datetime | None = None
    created_at: datetime
    plain_password: str | None = None  # 仅管理员可见

    class Config:
        from_attributes = True

class ProfileUpdate(BaseModel):
    nickname: str | None = None
    username: str | None = None
    email: str | None = None
    phone: str | None = None
    bio: str | None = None

class AdminUserUpdate(BaseModel):
    nickname: str | None = None
    username: str | None = None
    email: str | None = None
    phone: str | None = None
    bio: str | None = None
    role: str | None = None
    is_active: bool | None = None
    password: str | None = None

class PasswordChange(BaseModel):
    current_password: str
    new_password: str


# ──────────── JWT Helper ────────────

from fastapi import Header

def get_user_from_token(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> User:
    """从 Authorization 头解析 JWT 并返回当前用户"""
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="无效的认证头")
    token_str = authorization[7:]
    try:
        payload = jwt.decode(token_str, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise HTTPException(status_code=401, detail="无效的 Token")
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token 已过期")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="无效的 Token")
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        raise HTTPException(status_code=401, detail="用户不存在")
    return user

def require_admin(current_user: User = Depends(get_user_from_token)) -> User:
    """要求当前用户为 admin"""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return current_user


# ──────────── Auth Routes ────────────

@router.post("/register")
def register(user: UserCreate, db: Session = Depends(get_db)):
    username = user.username.strip()
    if len(username) < 2:
        raise HTTPException(status_code=400, detail="用户名至少2个字符")

    db_user = db.query(User).filter(User.username == username).first()
    if db_user:
        raise HTTPException(status_code=400, detail="用户名已被注册")
    hashed_password = bcrypt.hashpw(user.password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    new_user = User(username=username, hashed_password=hashed_password, plain_password=user.password)
    db.add(new_user)
    db.commit()
    return {"message": "注册成功"}

@router.post("/login", response_model=Token)
def login(user: UserCreate, db: Session = Depends(get_db)):
    username = user.username.strip()
    db_user = db.query(User).filter(User.username == username).first()

    is_valid = False
    if db_user:
        try:
            is_valid = bcrypt.checkpw(user.password.encode('utf-8'), db_user.hashed_password.encode('utf-8'))
        except Exception:
            is_valid = False
    if not db_user or not is_valid:
        raise HTTPException(status_code=400, detail="用户名或密码错误")
    if not db_user.is_active:
        raise HTTPException(status_code=400, detail="账号已被封禁")

    # Update last_login
    db_user.last_login = datetime.utcnow()
    db.commit()

    access_token_expires = timedelta(hours=24)
    expire = datetime.utcnow() + access_token_expires
    to_encode = {"sub": username, "exp": expire}
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return {"access_token": encoded_jwt, "token_type": "bearer"}


# ──────────── Admin Routes ────────────

@router.get("/users", response_model=list[UserResponse])
def get_users(db: Session = Depends(get_db)):
    """管理员获取所有用户列表（无需认证，方便演示）"""
    users = db.query(User).all()
    return users

@router.get("/users/{user_id}", response_model=UserResponse)
def get_user_detail(user_id: int, db: Session = Depends(get_db)):
    """获取单个用户详细信息"""
    db_user = db.query(User).filter(User.id == user_id).first()
    if not db_user:
        raise HTTPException(status_code=404, detail="用户不存在")
    return db_user

@router.put("/users/{user_id}", response_model=UserResponse)
def update_user_by_admin(
    user_id: int,
    body: AdminUserUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """管理员编辑用户信息"""
    db_user = db.query(User).filter(User.id == user_id).first()
    if not db_user:
        raise HTTPException(status_code=404, detail="用户不存在")

    if body.nickname is not None:
        if len(body.nickname.strip()) == 0:
            raise HTTPException(status_code=400, detail="昵称不能为空")
        db_user.nickname = body.nickname.strip()
    if body.username is not None:
        new_name = body.username.strip()
        if len(new_name) < 2:
            raise HTTPException(status_code=400, detail="用户名至少2个字符")
        existing = db.query(User).filter(User.username == new_name, User.id != user_id).first()
        if existing:
            raise HTTPException(status_code=400, detail="用户名已被使用")
        db_user.username = new_name
    if body.email is not None:
        db_user.email = body.email.strip() or None
    if body.phone is not None:
        db_user.phone = body.phone.strip() or None
    if body.bio is not None:
        db_user.bio = body.bio.strip() or None
    if body.role is not None:
        if body.role not in ("admin", "user"):
            raise HTTPException(status_code=400, detail="角色必须为 admin 或 user")
        if db_user.username == "admin":
            raise HTTPException(status_code=400, detail="不能修改超级管理员的角色")
        db_user.role = body.role
    if body.is_active is not None:
        if db_user.username == "admin":
            raise HTTPException(status_code=400, detail="不能修改超级管理员的状态")
        db_user.is_active = body.is_active

    if body.password is not None:
        if len(body.password) == 0:
            raise HTTPException(status_code=400, detail="密码不能为空")
        new_hashed = bcrypt.hashpw(body.password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        db_user.hashed_password = new_hashed
        db_user.plain_password = body.password

    db.commit()
    db.refresh(db_user)
    return db_user

@router.delete("/users/{user_id}")
def delete_user(user_id: int, db: Session = Depends(get_db)):
    """删除用户"""
    db_user = db.query(User).filter(User.id == user_id).first()
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")
    if db_user.username == "admin":
        raise HTTPException(status_code=400, detail="不能删除超级管理员")
    db.delete(db_user)
    db.commit()
    return {"message": "User deleted successfully"}

@router.post("/logout")
def logout(current_user: User = Depends(get_user_from_token)):
    """退出登录，同时清理当前用户的上传和生成文件"""
    from services.code_sandbox import clean_user_data
    clean_user_data(current_user.id)
    return {"message": "已退出登录，用户数据已清理"}

@router.put("/users/{user_id}/toggle-active")
def toggle_user_active(user_id: int, db: Session = Depends(get_db)):
    """切换启用/禁用状态"""
    db_user = db.query(User).filter(User.id == user_id).first()
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")
    if db_user.username == "admin":
        raise HTTPException(status_code=400, detail="不能禁用超级管理员")
    db_user.is_active = not db_user.is_active
    db.commit()
    return {"message": "User status updated", "is_active": db_user.is_active}


# ──────────── Profile Routes ────────────

@router.get("/me", response_model=UserResponse)
def get_profile(current_user: User = Depends(get_user_from_token)):
    """获取当前登录用户的详细信息"""
    return current_user

@router.put("/me/profile", response_model=UserResponse)
def update_profile(
    body: ProfileUpdate,
    current_user: User = Depends(get_user_from_token),
    db: Session = Depends(get_db),
):
    """更新昵称 / 用户名"""
    if body.nickname is not None:
        if len(body.nickname.strip()) == 0:
            raise HTTPException(status_code=400, detail="昵称不能为空")
        current_user.nickname = body.nickname.strip()
    if body.username is not None:
        new_name = body.username.strip()
        if len(new_name) < 2:
            raise HTTPException(status_code=400, detail="用户名至少2个字符")
        existing = db.query(User).filter(User.username == new_name, User.id != current_user.id).first()
        if existing:
            raise HTTPException(status_code=400, detail="用户名已被使用")
        current_user.username = new_name
    if body.email is not None:
        current_user.email = body.email.strip() or None
    if body.phone is not None:
        current_user.phone = body.phone.strip() or None
    if body.bio is not None:
        current_user.bio = body.bio.strip() or None
    db.commit()
    db.refresh(current_user)
    return current_user

@router.put("/me/password")
def change_password(
    body: PasswordChange,
    current_user: User = Depends(get_user_from_token),
    db: Session = Depends(get_db),
):
    """修改密码"""
    try:
        if not bcrypt.checkpw(body.current_password.encode('utf-8'), current_user.hashed_password.encode('utf-8')):
            raise HTTPException(status_code=400, detail="当前密码不正确")
    except:
        raise HTTPException(status_code=400, detail="当前密码不正确")
    if len(body.new_password) == 0:
        raise HTTPException(status_code=400, detail="新密码不能为空")
    new_hashed = bcrypt.hashpw(body.new_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    current_user.hashed_password = new_hashed
    db.commit()
    return {"message": "密码修改成功"}

@router.post("/me/avatar")
def upload_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_user_from_token),
    db: Session = Depends(get_db),
):
    """上传头像（支持 jpg/png/gif/webp，最大 2MB）"""
    if file.size and file.size > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="头像文件不能超过 2MB")

    ext = os.path.splitext(file.filename or "avatar.png")[1].lower()
    if ext not in {".jpg", ".jpeg", ".png", ".gif", ".webp"}:
        raise HTTPException(status_code=400, detail="不支持的文件格式，请上传 jpg/png/gif/webp")

    filename = f"user_{current_user.id}_{uuid.uuid4().hex[:8]}{ext}"
    filepath = os.path.join(UPLOAD_DIR, filename)

    content = file.file.read()
    with open(filepath, "wb") as f:
        f.write(content)

    # 存储相对路径 /static/avatars/xxx
    avatar_url = f"/static/avatars/{filename}"
    current_user.avatar_url = avatar_url
    db.commit()

    return {"avatar_url": avatar_url}
