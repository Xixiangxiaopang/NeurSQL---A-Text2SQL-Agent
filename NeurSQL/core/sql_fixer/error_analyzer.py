from dataclasses import dataclass
from enum import Enum
from typing import Optional, List
import re
from loguru import logger


class ErrorType(Enum):
    COLUMN_NOT_FOUND = "column_not_found"
    TABLE_NOT_FOUND = "table_not_found"
    SYNTAX_ERROR = "syntax_error"
    TYPE_MISMATCH = "type_mismatch"
    PERMISSION_DENIED = "permission_denied"
    UNKNOWN = "unknown"


@dataclass
class ErrorAnalysis:
    error_type: ErrorType
    error_message: str
    error_position: Optional[int]
    suggested_fixes: List[str]
    is_fixable: bool
    confidence: float
    extracted_name: Optional[str] = None


class ErrorAnalyzer:
    """
    SQL 错误分析器
    
    职责：
    1. 解析数据库返回的错误信息
    2. 分类错误类型
    3. 提取错误位置和上下文
    4. 生成修正建议
    """
    
    def __init__(self, db_type: str = "postgresql"):
        self.db_type = db_type.lower()
        self._init_patterns()
    
    def _init_patterns(self):
        self.patterns = {
            ErrorType.COLUMN_NOT_FOUND: [
                (r'column "([^"]+)" does not exist', 'postgresql'),
                (r"column '([^']+)' does not exist", 'mysql'),
                (r'no such column: ([^\s]+)', 'sqlite'),
                (r"Unknown column '([^']+)'", 'mysql'),
            ],
            ErrorType.TABLE_NOT_FOUND: [
                (r'relation "([^"]+)" does not exist', 'postgresql'),
                (r"Table '([^']+)' doesn't exist", 'mysql'),
                (r'no such table: ([^\s]+)', 'sqlite'),
                (r"Unknown table '([^']+)'", 'mysql'),
            ],
            ErrorType.SYNTAX_ERROR: [
                (r'syntax error at or near "([^"]+)"', 'postgresql'),
                (r"You have an error in your SQL syntax.*near '([^']+)'", 'mysql'),
                (r'near "([^"]+)": syntax error', 'sqlite'),
            ],
            ErrorType.TYPE_MISMATCH: [
                (r'operator does not exist: ([^\s]+)', 'postgresql'),
                (r'cannot cast type ([^\s]+)', 'postgresql'),
                (r"Truncated incorrect ([^\s]+) value", 'mysql'),
            ],
            ErrorType.PERMISSION_DENIED: [
                (r'permission denied for ([^\s]+)', 'postgresql'),
                (r"Access denied for user", 'mysql'),
            ]
        }
    
    def analyze(self, sql: str, error_message: str) -> ErrorAnalysis:
        error_type = self._detect_error_type(error_message)
        error_position = self._extract_error_position(error_message)
        extracted_name = self._extract_error_name(error_message, error_type)
        suggested_fixes = self._generate_suggestions(error_type, extracted_name, sql)
        is_fixable = self._is_fixable(error_type)
        confidence = self._calculate_confidence(error_type, extracted_name)
        
        logger.info(f"[ErrorAnalyzer] 错误类型: {error_type.value}, 可修复: {is_fixable}, 置信度: {confidence:.2f}")
        
        return ErrorAnalysis(
            error_type=error_type,
            error_message=error_message,
            error_position=error_position,
            suggested_fixes=suggested_fixes,
            is_fixable=is_fixable,
            confidence=confidence,
            extracted_name=extracted_name
        )
    
    def _detect_error_type(self, error_message: str) -> ErrorType:
        error_lower = error_message.lower()
        
        for error_type, patterns in self.patterns.items():
            for pattern, db in patterns:
                if re.search(pattern, error_message, re.IGNORECASE):
                    return error_type
        
        if 'permission' in error_lower or 'denied' in error_lower or 'access' in error_lower:
            return ErrorType.PERMISSION_DENIED
        
        if 'syntax' in error_lower:
            return ErrorType.SYNTAX_ERROR
        
        return ErrorType.UNKNOWN
    
    def _extract_error_position(self, error_message: str) -> Optional[int]:
        position_patterns = [
            r'at position (\d+)',
            r'at character (\d+)',
            r'LINE \d+:(\d+)',
        ]
        
        for pattern in position_patterns:
            match = re.search(pattern, error_message)
            if match:
                return int(match.group(1))
        
        return None
    
    def _extract_error_name(self, error_message: str, error_type: ErrorType) -> Optional[str]:
        if error_type not in self.patterns:
            return None
        
        for pattern, db in self.patterns[error_type]:
            match = re.search(pattern, error_message, re.IGNORECASE)
            if match:
                return match.group(1)
        
        return None
    
    def _generate_suggestions(self, error_type: ErrorType, extracted_name: Optional[str], sql: str) -> List[str]:
        suggestions = []
        
        if error_type == ErrorType.COLUMN_NOT_FOUND and extracted_name:
            suggestions.append(f"检查字段名 '{extracted_name}' 是否正确")
            suggestions.append("查看表结构确认可用字段")
        
        elif error_type == ErrorType.TABLE_NOT_FOUND and extracted_name:
            suggestions.append(f"检查表名 '{extracted_name}' 是否正确")
            suggestions.append("确认表是否存在于当前数据库")
        
        elif error_type == ErrorType.SYNTAX_ERROR:
            suggestions.append("检查 SQL 语法")
            suggestions.append("确认关键字拼写正确")
        
        elif error_type == ErrorType.TYPE_MISMATCH:
            suggestions.append("检查数据类型是否匹配")
            suggestions.append("添加类型转换")
        
        return suggestions
    
    def _is_fixable(self, error_type: ErrorType) -> bool:
        return error_type in [
            ErrorType.COLUMN_NOT_FOUND,
            ErrorType.TABLE_NOT_FOUND,
            ErrorType.SYNTAX_ERROR,
            ErrorType.TYPE_MISMATCH,
        ]
    
    def _calculate_confidence(self, error_type: ErrorType, extracted_name: Optional[str]) -> float:
        base_confidence = {
            ErrorType.COLUMN_NOT_FOUND: 0.8,
            ErrorType.TABLE_NOT_FOUND: 0.8,
            ErrorType.SYNTAX_ERROR: 0.6,
            ErrorType.TYPE_MISMATCH: 0.7,
            ErrorType.PERMISSION_DENIED: 0.0,
            ErrorType.UNKNOWN: 0.0,
        }
        
        confidence = base_confidence.get(error_type, 0.0)
        
        if extracted_name and error_type in [ErrorType.COLUMN_NOT_FOUND, ErrorType.TABLE_NOT_FOUND]:
            confidence = min(confidence + 0.1, 1.0)
        
        return confidence
