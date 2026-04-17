import re
from typing import Optional, List
from loguru import logger

from NeurSQL.config.settings import Settings
from NeurSQL.core.database_manager import DatabaseManager
from NeurSQL.core.ux.models import ExecutionPreview


class ExecutionPreviewer:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.db_manager = DatabaseManager()
    
    async def preview(self, sql: str, db_url: str) -> ExecutionPreview:
        try:
            engine = self.db_manager.get_engine(db_url)
            dialect = engine.dialect.name
            
            explain_sql = self._build_explain_sql(sql, dialect)
            
            with engine.connect() as conn:
                result = conn.execute(explain_sql)
                plan = result.fetchall()
            
            return self._parse_explain_result(sql, plan, dialect)
        except Exception as e:
            logger.warning(f"[ExecutionPreviewer] 无法获取执行计划: {e}")
            return ExecutionPreview(
                sql=sql,
                is_safe=False,
                warnings=[f"无法获取执行计划: {str(e)}"]
            )
    
    def _build_explain_sql(self, sql: str, dialect: str) -> str:
        if dialect == 'mysql':
            return f"EXPLAIN {sql}"
        elif dialect == 'postgresql':
            return f"EXPLAIN ANALYZE {sql}"
        elif dialect == 'sqlite':
            return f"EXPLAIN QUERY PLAN {sql}"
        else:
            return f"EXPLAIN {sql}"
    
    def _parse_explain_result(self, sql: str, plan: list, dialect: str) -> ExecutionPreview:
        tables = self._extract_tables_from_sql(sql)
        warnings = []
        
        if dialect == 'mysql':
            for row in plan:
                row_dict = row._asdict() if hasattr(row, '_asdict') else {}
                if 'ALL' in str(row_dict.get('type', '')):
                    table = row_dict.get('table', '')
                    warnings.append(f"表 {table} 使用全表扫描，可能影响性能")
        
        elif dialect == 'sqlite':
            for row in plan:
                row_str = str(row)
                if 'SCAN' in row_str.upper():
                    warnings.append("查询使用了全表扫描")
        
        return ExecutionPreview(
            sql=sql,
            tables_scanned=tables,
            warnings=warnings,
            is_safe=len(warnings) == 0
        )
    
    def _extract_tables_from_sql(self, sql: str) -> List[str]:
        sql_upper = sql.upper()
        
        from_match = re.findall(r'\bFROM\s+(\w+)', sql_upper)
        join_match = re.findall(r'\bJOIN\s+(\w+)', sql_upper)
        
        return list(set(from_match + join_match))
