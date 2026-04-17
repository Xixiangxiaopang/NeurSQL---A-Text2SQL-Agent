from dataclasses import dataclass, field
from typing import Optional, List
import numpy as np


@dataclass
class Example:
    id: str
    question: str
    sql: str
    tables: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    difficulty: str = "medium"
    embedding: Optional[np.ndarray] = None
    
    def to_prompt_string(self) -> str:
        return f"问题: {self.question}\nSQL: {self.sql}"
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "question": self.question,
            "sql": self.sql,
            "tables": self.tables,
            "tags": self.tags,
            "difficulty": self.difficulty
        }


@dataclass
class ExampleCollection:
    examples: List[Example]
    total_count: int
    avg_difficulty: float
    
    def to_dict(self) -> dict:
        return {
            "examples": [e.to_dict() for e in self.examples],
            "total_count": self.total_count,
            "avg_difficulty": self.avg_difficulty
        }
