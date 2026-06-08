import json
import uuid
from datetime import datetime
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from chat_database import ChatSessionLocal
from models.chat import ChatMessage, ChatSession


def _now() -> datetime:
    return datetime.utcnow()


def _title_from_query(query: str) -> str:
    title = (query or "").strip().replace("\n", " ")[:40]
    return title or "新对话"


def _preview(text: str) -> str:
    return (text or "").strip().replace("\n", " ")[:100]


def _serialize_charts(charts: Any) -> Optional[str]:
    if not charts:
        return None
    try:
        return json.dumps(charts, ensure_ascii=False)
    except Exception:
        return None


def _parse_charts(charts_json: Optional[str]) -> list[dict[str, Any]]:
    if not charts_json:
        return []
    try:
        data = json.loads(charts_json)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _refresh_session_summary(db: Session, session: ChatSession, preview: str):
    session.preview = _preview(preview)
    session.message_count = db.query(ChatMessage).filter(
        ChatMessage.session_id == session.id,
        ChatMessage.user_id == session.user_id,
    ).count()
    session.updated_at = _now()
    db.add(session)


def get_session_or_404(db: Session, user_id: int, session_id: str) -> ChatSession:
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_id == user_id,
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    return session


def get_or_create_session(db: Session, user_id: int, session_id: Optional[str], first_query: str) -> ChatSession:
    if session_id:
        return get_session_or_404(db, user_id, session_id)

    session = ChatSession(
        id=str(uuid.uuid4()),
        user_id=user_id,
        title=_title_from_query(first_query),
        preview=_preview(first_query),
        message_count=0,
        created_at=_now(),
        updated_at=_now(),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def list_sessions(db: Session, user_id: int, limit: int = 20, offset: int = 0) -> list[dict[str, Any]]:
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    sessions = db.query(ChatSession).filter(ChatSession.user_id == user_id).order_by(
        ChatSession.updated_at.desc()
    ).offset(offset).limit(limit).all()
    return [session_to_dict(s) for s in sessions]


def append_user_message(db: Session, session: ChatSession, query: str) -> ChatMessage:
    message = ChatMessage(
        session_id=session.id,
        user_id=session.user_id,
        role="user",
        content=query.strip(),
        created_at=_now(),
    )
    db.add(message)
    db.flush()
    _refresh_session_summary(db, session, query)
    db.commit()
    db.refresh(message)
    return message


def append_assistant_message(db: Session, session: ChatSession, result: dict[str, Any], is_error: bool = False) -> ChatMessage:
    data = result.get("data") or {}
    charts = result.get("charts") or []
    insights = result.get("insights") or ""
    content = insights or result.get("message") or ""
    message = ChatMessage(
        session_id=session.id,
        user_id=session.user_id,
        role="assistant",
        content=content,
        sql_query=data.get("sql_query"),
        sql_error=data.get("sql_error"),
        intent=data.get("intent"),
        insights=insights or None,
        charts_json=_serialize_charts(charts),
        is_error=is_error,
        created_at=_now(),
    )
    db.add(message)
    db.flush()
    _refresh_session_summary(db, session, content)
    db.commit()
    db.refresh(message)
    return message


def append_assistant_message_by_session_id(user_id: int, session_id: str, result: dict[str, Any], is_error: bool = False):
    db = ChatSessionLocal()
    try:
        session = get_session_or_404(db, user_id, session_id)
        append_assistant_message(db, session, result, is_error=is_error)
    finally:
        db.close()


def load_recent_history(db: Session, user_id: int, session_id: str, limit: int = 6) -> list[dict[str, Any]]:
    messages = db.query(ChatMessage).filter(
        ChatMessage.session_id == session_id,
        ChatMessage.user_id == user_id,
    ).order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).limit(limit).all()
    messages.reverse()

    history: list[dict[str, Any]] = []
    for m in messages:
        if m.role == "user":
            history.append({"role": "user", "query": m.content, "sql_query": None, "insights": None})
        elif m.role == "assistant":
            history.append({
                "role": "assistant",
                "query": "",
                "sql_query": m.sql_query,
                "insights": m.insights or m.content,
            })
    return history


def session_to_dict(session: ChatSession) -> dict[str, Any]:
    return {
        "id": session.id,
        "title": session.title,
        "preview": session.preview or "",
        "message_count": session.message_count or 0,
        "created_at": session.created_at.isoformat() if session.created_at else None,
        "updated_at": session.updated_at.isoformat() if session.updated_at else None,
    }


def message_to_dict(message: ChatMessage) -> dict[str, Any]:
    return {
        "id": str(message.id),
        "role": message.role,
        "content": message.content,
        "sql_query": message.sql_query,
        "sql_error": message.sql_error,
        "intent": message.intent,
        "insights": message.insights,
        "charts": _parse_charts(message.charts_json),
        "is_error": message.is_error,
        "created_at": message.created_at.isoformat() if message.created_at else None,
    }


def get_session_detail(db: Session, user_id: int, session_id: str) -> dict[str, Any]:
    session = get_session_or_404(db, user_id, session_id)
    messages = db.query(ChatMessage).filter(
        ChatMessage.session_id == session.id,
        ChatMessage.user_id == user_id,
    ).order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc()).all()
    return {
        "session": session_to_dict(session),
        "messages": [message_to_dict(m) for m in messages],
    }


def delete_session(db: Session, user_id: int, session_id: str):
    session = get_session_or_404(db, user_id, session_id)
    db.query(ChatMessage).filter(
        ChatMessage.session_id == session.id,
        ChatMessage.user_id == user_id,
    ).delete(synchronize_session=False)
    db.delete(session)
    db.commit()


def clear_sessions(db: Session, user_id: int):
    session_ids = [row[0] for row in db.query(ChatSession.id).filter(ChatSession.user_id == user_id).all()]
    if session_ids:
        db.query(ChatMessage).filter(
            ChatMessage.user_id == user_id,
            ChatMessage.session_id.in_(session_ids),
        ).delete(synchronize_session=False)
        db.query(ChatSession).filter(ChatSession.user_id == user_id).delete(synchronize_session=False)
    db.commit()
