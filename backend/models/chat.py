from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Index, Integer, String, Text

from chat_database import ChatBase as Base


class ChatSession(Base):
    """用户聊天会话表（独立聊天历史库）"""
    __tablename__ = "chat_sessions"
    __table_args__ = (
        Index("idx_chat_sessions_user_updated", "user_id", "updated_at"),
        {"extend_existing": True},
    )

    id = Column(String(36), primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    title = Column(String(100), nullable=False, default="新对话")
    preview = Column(Text, nullable=True)
    message_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow, index=True)


class ChatMessage(Base):
    """用户聊天消息表（独立聊天历史库）"""
    __tablename__ = "chat_messages"
    __table_args__ = (
        Index("idx_chat_messages_session_created", "session_id", "created_at"),
        Index("idx_chat_messages_user_created", "user_id", "created_at"),
        {"extend_existing": True},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(36), nullable=False, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False, default="")
    sql_query = Column(Text, nullable=True)
    sql_error = Column(Text, nullable=True)
    intent = Column(String(50), nullable=True)
    insights = Column(Text, nullable=True)
    charts_json = Column(Text, nullable=True)
    is_error = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow, index=True)
