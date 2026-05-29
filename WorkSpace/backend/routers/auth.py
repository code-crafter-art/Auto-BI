from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from database import get_db
from models.user import User
import bcrypt
import jwt
from datetime import datetime, timedelta

router = APIRouter(prefix="/api/auth", tags=["认证"])

SECRET_KEY = "super_secret_key_auto_bi"
ALGORITHM = "HS256"

class UserCreate(BaseModel):
    username: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class UserResponse(BaseModel):
    id: int
    username: str
    is_active: bool
    created_at: datetime
    
    class Config:
        from_attributes = True

@router.post("/register")
def register(user: UserCreate, db: Session = Depends(get_db)):
    db_user = db.query(User).filter(User.username == user.username).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Username already registered")
    hashed_password = bcrypt.hashpw(user.password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    new_user = User(username=user.username, hashed_password=hashed_password)
    db.add(new_user)
    db.commit()
    return {"message": "User registered successfully"}

@router.post("/login", response_model=Token)
def login(user: UserCreate, db: Session = Depends(get_db)):
    db_user = db.query(User).filter(User.username == user.username).first()
    
    is_valid = False
    if db_user:
        try:
            is_valid = bcrypt.checkpw(user.password.encode('utf-8'), db_user.hashed_password.encode('utf-8'))
        except:
            is_valid = False
    if not db_user or not is_valid:
        raise HTTPException(status_code=400, detail="Incorrect username or password")
    if not db_user.is_active:
        raise HTTPException(status_code=400, detail="账号已被封禁")
    
    access_token_expires = timedelta(hours=24)
    expire = datetime.utcnow() + access_token_expires
    to_encode = {"sub": user.username, "exp": expire}
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return {"access_token": encoded_jwt, "token_type": "bearer"}

@router.get("/users", response_model=list[UserResponse])
def get_users(db: Session = Depends(get_db)):
    """管理员获取所有用户列表"""
    users = db.query(User).all()
    return users

@router.delete("/users/{user_id}")
def delete_user(user_id: int, db: Session = Depends(get_db)):
    """删除或封禁用户（此处为物理删除演示）"""
    db_user = db.query(User).filter(User.id == user_id).first()
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")
    if db_user.username == "admin":
        raise HTTPException(status_code=400, detail="不能删除超级管理员")
    db.delete(db_user)
    db.commit()
    return {"message": "User deleted successfully"}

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
