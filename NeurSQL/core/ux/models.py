from dataclasses import dataclass, field
from typing import List, Optional, Any


@dataclass
class Insight:
    type: str
    title: str
    description: str
    importance: str = "medium"
    
    def to_dict(self) -> dict:
        return {
            "type": self.type,
            "title": self.title,
            "description": self.description,
            "importance": self.importance
        }


@dataclass
class EnhancedExplanation:
    summary: str
    insights: List[Insight] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    follow_up_questions: List[str] = field(default_factory=list)
    
    def to_dict(self) -> dict:
        return {
            "summary": self.summary,
            "insights": [i.to_dict() for i in self.insights],
            "recommendations": self.recommendations,
            "follow_up_questions": self.follow_up_questions
        }


@dataclass
class Suggestion:
    type: str
    question: str
    description: str
    confidence: float
    
    def to_dict(self) -> dict:
        return {
            "type": self.type,
            "question": self.question,
            "description": self.description,
            "confidence": self.confidence
        }


@dataclass
class ExecutionPreview:
    sql: str
    estimated_rows: Optional[int] = None
    estimated_time_ms: Optional[int] = None
    tables_scanned: List[str] = field(default_factory=list)
    indexes_used: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    is_safe: bool = True
    
    def to_dict(self) -> dict:
        return {
            "sql": self.sql,
            "estimated_rows": self.estimated_rows,
            "estimated_time_ms": self.estimated_time_ms,
            "tables_scanned": self.tables_scanned,
            "indexes_used": self.indexes_used,
            "warnings": self.warnings,
            "is_safe": self.is_safe
        }
