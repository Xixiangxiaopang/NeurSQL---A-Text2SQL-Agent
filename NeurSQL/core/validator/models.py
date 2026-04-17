from dataclasses import dataclass, field
from typing import List, Optional
from enum import Enum


class ValidationLevel(Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


@dataclass
class ValidationIssue:
    level: ValidationLevel
    code: str
    message: str
    position: Optional[int] = None
    suggestion: Optional[str] = None
    related_token: Optional[str] = None
    
    def to_dict(self) -> dict:
        return {
            "level": self.level.value,
            "code": self.code,
            "message": self.message,
            "position": self.position,
            "suggestion": self.suggestion,
            "related_token": self.related_token
        }


@dataclass
class ValidationResult:
    is_valid: bool
    issues: List[ValidationIssue] = field(default_factory=list)
    errors: List[ValidationIssue] = field(default_factory=list)
    warnings: List[ValidationIssue] = field(default_factory=list)
    
    def has_errors(self) -> bool:
        return len(self.errors) > 0
    
    def has_warnings(self) -> bool:
        return len(self.warnings) > 0
    
    def get_error_messages(self) -> List[str]:
        return [i.message for i in self.errors]
    
    def get_warning_messages(self) -> List[str]:
        return [i.message for i in self.warnings]
    
    def to_dict(self) -> dict:
        return {
            "is_valid": self.is_valid,
            "issues": [i.to_dict() for i in self.issues],
            "errors": [i.to_dict() for i in self.errors],
            "warnings": [i.to_dict() for i in self.warnings]
        }
