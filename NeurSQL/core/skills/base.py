from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, Dict, Any
from enum import Enum


class SkillType(Enum):
    CHAT = "chat"
    SQL_QUERY = "sql_query"
    MULTI_STEP_QUERY = "multi_step_query"
    DATA_ANALYTICS = "data_analytics"
    UNKNOWN = "unknown"


@dataclass
class SkillContext:
    user_input: str
    original_input: str = ""
    db_url: Optional[str] = None
    db_name: Optional[str] = None
    use_rag: bool = True
    session_id: Optional[str] = None
    history: str = ""
    compact_context: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        if not self.original_input:
            self.original_input = self.user_input
        if self.extra is None:
            self.extra = {}


@dataclass
class SkillResult:
    success: bool
    skill_type: SkillType
    response: str
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    
    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "skill_type": self.skill_type.value,
            "response": self.response,
            "data": self.data,
            "error": self.error
        }


class BaseSkill(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        pass
    
    @property
    @abstractmethod
    def skill_type(self) -> SkillType:
        pass
    
    @property
    def description(self) -> str:
        return ""
    
    @abstractmethod
    async def execute(self, context: SkillContext) -> SkillResult:
        pass
    
    def can_handle(self, context: SkillContext) -> bool:
        return True
