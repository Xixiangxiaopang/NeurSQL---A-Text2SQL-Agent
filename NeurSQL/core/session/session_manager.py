import uuid
import re
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from datetime import datetime
import json


@dataclass
class Message:
    role: str
    content: str
    sql: Optional[str] = None
    result_summary: Optional[str] = None
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def to_dict(self) -> dict:
        return {
            "role": self.role,
            "content": self.content,
            "sql": self.sql,
            "result_summary": self.result_summary,
            "timestamp": self.timestamp
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "Message":
        return cls(
            role=data.get("role", "user"),
            content=data.get("content", ""),
            sql=data.get("sql"),
            result_summary=data.get("result_summary"),
            timestamp=data.get("timestamp", datetime.now().isoformat())
        )


@dataclass
class Session:
    session_id: str
    messages: List[Message] = field(default_factory=list)
    context: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def add_message(self, message: Message):
        self.messages.append(message)
        self.updated_at = datetime.now().isoformat()
    
    def get_recent_messages(self, n: int = 10) -> List[Message]:
        return self.messages[-n:]
    
    def get_context_string(self, n: int = 5) -> str:
        recent = self.get_recent_messages(n)
        lines = []
        
        if self.context:
            last_query_parts = []
            if self.context.get("last_question"):
                last_query_parts.append(f"上次问题: {self.context['last_question']}")
            if self.context.get("last_sql"):
                last_query_parts.append(f"上次SQL: {self.context['last_sql']}")
            if self.context.get("last_tables"):
                last_query_parts.append(f"涉及的表: {', '.join(self.context['last_tables'])}")
            if self.context.get("last_result_summary"):
                last_query_parts.append(f"结果: {self.context['last_result_summary']}")
            if self.context.get("last_action_type"):
                last_query_parts.append(f"查询类型: {self.context['last_action_type']}")
            
            if last_query_parts:
                lines.append("【上次查询详情】")
                lines.extend(last_query_parts)
                lines.append("")
        
        lines.append("【对话历史】")
        for msg in recent:
            if msg.role == "user":
                lines.append(f"用户: {msg.content}")
            else:
                lines.append(f"助手: {msg.content}")
                if msg.sql:
                    lines.append(f"  [SQL: {msg.sql}]")
                if msg.result_summary:
                    lines.append(f"  [结果: {msg.result_summary}]")
        
        return "\n".join(lines)
    
    def get_compact_context(self) -> str:
        """
        获取紧凑上下文字符串（目标约 100 token）
        格式: tables=xxx | conds=key=value&key=value | metric=xxx | last_q=xxx
        """
        parts = []
        
        if self.context.get("last_tables"):
            tables = self.context["last_tables"]
            if isinstance(tables, list):
                parts.append(f"tables={','.join(tables)}")
            else:
                parts.append(f"tables={tables}")
        
        if self.context.get("last_conditions"):
            conds = self.context["last_conditions"]
            if isinstance(conds, dict):
                cond_str = "&".join([f"{k}={v}" for k, v in conds.items()])
                parts.append(f"conds={cond_str}")
            elif isinstance(conds, str):
                parts.append(f"conds={conds}")
        
        if self.context.get("last_metric"):
            parts.append(f"metric={self.context['last_metric']}")
        
        if self.context.get("last_question"):
            last_q = self.context["last_question"]
            if len(last_q) > 50:
                last_q = last_q[:50] + "..."
            parts.append(f"last_q={last_q}")
        
        if self.context.get("last_action_type"):
            parts.append(f"action={self.context['last_action_type']}")
        
        return " | ".join(parts) if parts else ""
    
    def get_last_user_question(self) -> Optional[str]:
        """获取最近一轮用户问题"""
        for msg in reversed(self.messages):
            if msg.role == "user":
                return msg.content
        return None
    
    def has_valid_last_query(self) -> bool:
        """判断是否有有效的上一轮查询"""
        return bool(self.context.get("last_sql"))
    
    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "messages": [m.to_dict() for m in self.messages],
            "context": self.context,
            "created_at": self.created_at,
            "updated_at": self.updated_at
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "Session":
        return cls(
            session_id=data.get("session_id", ""),
            messages=[Message.from_dict(m) for m in data.get("messages", [])],
            context=data.get("context", {}),
            created_at=data.get("created_at", datetime.now().isoformat()),
            updated_at=data.get("updated_at", datetime.now().isoformat())
        )


class SessionManager:
    def __init__(self, max_sessions: int = 100, max_messages_per_session: int = 50):
        self._sessions: Dict[str, Session] = {}
        self._max_sessions = max_sessions
        self._max_messages = max_messages_per_session
    
    def create_session(self) -> Session:
        session_id = str(uuid.uuid4())[:8]
        session = Session(session_id=session_id)
        self._sessions[session_id] = session
        self._cleanup_if_needed()
        return session
    
    def get_session(self, session_id: str) -> Optional[Session]:
        return self._sessions.get(session_id)
    
    def get_or_create_session(self, session_id: Optional[str] = None) -> Session:
        if session_id and session_id in self._sessions:
            return self._sessions[session_id]
        return self.create_session()
    
    def add_message(self, session_id: str, message: Message):
        session = self.get_session(session_id)
        if session:
            session.add_message(message)
            if len(session.messages) > self._max_messages:
                session.messages = session.messages[-self._max_messages:]
    
    def update_context(self, session_id: str, key: str, value: Any):
        session = self.get_session(session_id)
        if session:
            session.context[key] = value
            session.updated_at = datetime.now().isoformat()
    
    def get_context(self, session_id: str, key: str, default: Any = None) -> Any:
        session = self.get_session(session_id)
        if session:
            return session.context.get(key, default)
        return default
    
    def delete_session(self, session_id: str):
        if session_id in self._sessions:
            del self._sessions[session_id]
    
    def clear_all(self):
        self._sessions.clear()
    
    def _cleanup_if_needed(self):
        if len(self._sessions) > self._max_sessions:
            sorted_sessions = sorted(
                self._sessions.items(),
                key=lambda x: x[1].updated_at
            )
            for session_id, _ in sorted_sessions[:len(self._sessions) - self._max_sessions]:
                del self._sessions[session_id]
    
    def list_sessions(self) -> List[dict]:
        return [
            {
                "session_id": s.session_id,
                "message_count": len(s.messages),
                "created_at": s.created_at,
                "updated_at": s.updated_at
            }
            for s in self._sessions.values()
        ]
