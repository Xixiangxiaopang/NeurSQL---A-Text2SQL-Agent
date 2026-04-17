from typing import List, Optional
from loguru import logger

try:
    import sqlparse
    HAS_SQLPARSE = True
except ImportError:
    HAS_SQLPARSE = False

from NeurSQL.core.validator.models import ValidationResult, ValidationIssue
from NeurSQL.core.validator.rules import (
    ValidationRule, TableExistsRule, ColumnExistsRule, 
    SyntaxRule, PerformanceRule
)


class SQLValidator:
    def __init__(self, custom_rules: List[ValidationRule] = None):
        self.rules = custom_rules or [
            SyntaxRule(),
            TableExistsRule(),
            ColumnExistsRule(),
            PerformanceRule(),
        ]
    
    def validate(self, sql: str, schema: dict) -> ValidationResult:
        if not HAS_SQLPARSE:
            logger.warning("[SQLValidator] sqlparse 未安装，跳过验证")
            return ValidationResult(is_valid=True)
        
        parsed = sqlparse.parse(sql)
        
        if not parsed:
            return ValidationResult(
                is_valid=False,
                errors=[ValidationIssue(
                    level="error",
                    code="PARSE_ERROR",
                    message="SQL 解析失败"
                )]
            )
        
        all_issues = []
        for statement in parsed:
            for rule in self.rules:
                try:
                    issues = rule.validate(statement, schema)
                    all_issues.extend(issues)
                except Exception as e:
                    logger.warning(f"[SQLValidator] 规则 {rule.name} 执行失败: {e}")
        
        errors = [i for i in all_issues if i.level.value == "error"]
        warnings = [i for i in all_issues if i.level.value == "warning"]
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            issues=all_issues,
            errors=errors,
            warnings=warnings
        )
    
    def quick_validate(self, sql: str) -> ValidationResult:
        if not HAS_SQLPARSE:
            return ValidationResult(is_valid=True)
        
        parsed = sqlparse.parse(sql)
        
        if not parsed:
            return ValidationResult(is_valid=False)
        
        syntax_rule = SyntaxRule()
        issues = syntax_rule.validate(parsed[0], {})
        
        errors = [i for i in issues if i.level.value == "error"]
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            issues=issues,
            errors=errors
        )
    
    def is_readonly(self, sql: str) -> bool:
        result = self.quick_validate(sql)
        for issue in result.issues:
            if issue.code == "FORBIDDEN_OPERATION":
                return False
        return True
    
    def get_suggestions(self, sql: str, schema: dict) -> List[str]:
        result = self.validate(sql, schema)
        suggestions = []
        for issue in result.issues:
            if issue.suggestion:
                suggestions.append(f"{issue.message}: {issue.suggestion}")
        return suggestions
