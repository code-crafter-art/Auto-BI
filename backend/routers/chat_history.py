from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from chat_database import get_chat_db
from models.user import User
from routers.auth import get_user_from_token
from services.chat_history_service import (
    clear_sessions,
    delete_session,
    get_session_detail,
    list_sessions,
)

router = APIRouter(prefix="/api/chat", tags=["聊天历史"])


@router.get("/sessions")
def get_chat_sessions(
    limit: int = 20,
    offset: int = 0,
    current_user: User = Depends(get_user_from_token),
    db: Session = Depends(get_chat_db),
):
    """获取当前用户的聊天会话列表"""
    return {"sessions": list_sessions(db, current_user.id, limit=limit, offset=offset)}


@router.get("/sessions/{session_id}")
def get_chat_session_detail(
    session_id: str,
    current_user: User = Depends(get_user_from_token),
    db: Session = Depends(get_chat_db),
):
    """获取当前用户的某个聊天会话详情"""
    return get_session_detail(db, current_user.id, session_id)


@router.delete("/sessions/{session_id}")
def delete_chat_session(
    session_id: str,
    current_user: User = Depends(get_user_from_token),
    db: Session = Depends(get_chat_db),
):
    """删除当前用户的某个聊天会话"""
    delete_session(db, current_user.id, session_id)
    return {"message": "删除成功"}


@router.delete("/sessions")
def clear_chat_sessions(
    current_user: User = Depends(get_user_from_token),
    db: Session = Depends(get_chat_db),
):
    """清空当前用户的所有聊天会话"""
    clear_sessions(db, current_user.id)
    return {"message": "清空成功"}
