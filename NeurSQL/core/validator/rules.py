from typing import List, Set
from difflib import get_close_matches
from loguru import logger

try:
    import sqlparse
    from sqlparse.tokens import Token
    HAS_SQLPARSE = True
except ImportError:
    HAS_SQLPARSE = False
    logger.warning("[validator] sqlparse 未安装，部分验证功能将不可用")

from NeurSQL.core.validator.models import ValidationIssue, ValidationLevel


class ValidationRule:
    name: str = "base_rule"
    
    def validate(self, parsed_sql, schema: dict) -> List[ValidationIssue]:
        raise NotImplementedError


class TableExistsRule(ValidationRule):
    name = "table_exists"
    
    def validate(self, parsed_sql, schema: dict) -> List[ValidationIssue]:
        if not HAS_SQLPARSE:
            return []
        
        issues = []
        tables_in_schema = set(schema.get('tables', {}).keys())
        
        for token in parsed_sql.flatten():
            if self._is_table_reference(token):
                table_name = self._extract_table_name(token.value)
                if table_name and table_name not in tables_in_schema:
                    similar = self._find_similar(table_name, tables_in_schema)
                    issues.append(ValidationIssue(
                        level=ValidationLevel.ERROR,
                        code="TABLE_NOT_FOUND",
                        message=f"表 '{table_name}' 不存在",
                        related_token=table_name,
                        suggestion=f"是否是: {', '.join(similar)}" if similar else None
                    ))
        
        return issues
    
    def _is_table_reference(self, token) -> bool:
        if not HAS_SQLPARSE:
            return False
        return token.ttype in (Token.Name, Token.Name.Table)
    
    def _extract_table_name(self, value: str) -> str:
        return value.strip('`"[]').split('.')[-1]
    
    def _find_similar(self, name: str, candidates: Set[str], top_k: int = 3) -> List[str]:
        return get_close_matches(name.lower(), [c.lower() for c in candidates], n=top_k)


class ColumnExistsRule(ValidationRule):
    name = "column_exists"
    
    def validate(self, parsed_sql, schema: dict) -> List[ValidationIssue]:
        if not HAS_SQLPARSE:
            return []
        
        issues = []
        
        for token in parsed_sql.flatten():
            if self._is_column_reference(token):
                column_name = token.value.strip('`"[]')
                
                if '.' in column_name:
                    table, col = column_name.split('.', 1)
                    if not self._column_in_table(col, table, schema):
                        issues.append(ValidationIssue(
                            level=ValidationLevel.ERROR,
                            code="COLUMN_NOT_FOUND",
                            message=f"字段 '{column_name}' 不存在",
                            related_token=column_name
                        ))
                else:
                    if not self._column_exists_anywhere(column_name, schema):
                        similar = self._find_similar_columns(column_name, schema)
                        issues.append(ValidationIssue(
                            level=ValidationLevel.ERROR,
                            code="COLUMN_NOT_FOUND",
                            message=f"字段 '{column_name}' 不存在",
                            related_token=column_name,
                            suggestion=f"是否是: {', '.join(similar)}" if similar else None
                        ))
        
        return issues
    
    def _is_column_reference(self, token) -> bool:
        if not HAS_SQLPARSE:
            return False
        return token.ttype in (Token.Name, Token.Name.Column)
    
    def _column_in_table(self, column: str, table: str, schema: dict) -> bool:
        table_schema = schema.get('tables', {}).get(table, {})
        columns = [c.get('name', '').lower() for c in table_schema.get('columns', [])]
        return column.lower() in columns
    
    def _column_exists_anywhere(self, column: str, schema: dict) -> bool:
        for table in schema.get('tables', {}).values():
            columns = [c.get('name', '').lower() for c in table.get('columns', [])]
            if column.lower() in columns:
                return True
        return False
    
    def _find_similar_columns(self, name: str, schema: dict, top_k: int = 3) -> List[str]:
        all_columns = []
        for table in schema.get('tables', {}).values():
            for col in table.get('columns', []):
                all_columns.append(col.get('name', ''))
        return get_close_matches(name.lower(), [c.lower() for c in all_columns], n=top_k)


class SyntaxRule(ValidationRule):
    name = "syntax_check"
    
    FORBIDDEN_KEYWORDS = {
        'INSERT', 'UPDATE', 'DELETE', 'DROP', 'CREATE', 'ALTER', 
        'TRUNCATE', 'REPLACE', 'GRANT', 'REVOKE'
    }
    
    def validate(self, parsed_sql, schema: dict) -> List[ValidationIssue]:
        if not HAS_SQLPARSE:
            return []
        
        issues = []
        
        first_keyword = None
        for token in parsed_sql.flatten():
            if HAS_SQLPARSE and token.ttype in (Token.Keyword, Token.Keyword.DML):
                first_keyword = token.value.upper()
                break
        
        if first_keyword and first_keyword in self.FORBIDDEN_KEYWORDS:
            issues.append(ValidationIssue(
                level=ValidationLevel.ERROR,
                code="FORBIDDEN_OPERATION",
                message=f"不允许执行 {first_keyword} 操作，只允许 SELECT 查询",
                related_token=first_keyword
            ))
        
        return issues


class PerformanceRule(ValidationRule):
    name = "performance_check"
    
    def validate(self, parsed_sql, schema: dict) -> List[ValidationIssue]:
        issues = []
        sql_str = str(parsed_sql).upper()
        
        if 'SELECT *' in sql_str:
            issues.append(ValidationIssue(
                level=ValidationLevel.WARNING,
                code="SELECT_STAR",
                message="使用 SELECT * 可能影响性能，建议指定具体字段"
            ))
        
        if 'WHERE' not in sql_str and 'LIMIT' not in sql_str:
            issues.append(ValidationIssue(
                level=ValidationLevel.WARNING,
                code="NO_WHERE_CLAUSE",
                message="查询没有 WHERE 条件，可能返回大量数据"
            ))
        
        if sql_str.count('JOIN') > 3:
            issues.append(ValidationIssue(
                level=ValidationLevel.WARNING,
                code="TOO_MANY_JOINS",
                message="JOIN 数量较多，可能影响查询性能"
            ))
        
        return issues
