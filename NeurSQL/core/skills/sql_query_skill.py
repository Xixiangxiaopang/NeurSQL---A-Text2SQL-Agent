from typing import Optional, List
from loguru import logger

from NeurSQL.config.settings import Settings
from NeurSQL.core.skills.base import BaseSkill, SkillContext, SkillResult, SkillType
from NeurSQL.core.sql_generator import generate_sql
from NeurSQL.core.executor import execute_sql, explain_result
from NeurSQL.core.safety import is_readonly
from NeurSQL.core.rag.client import LightRAGClient
from NeurSQL.core.sql_fixer import SQLFixer, FixResult
from NeurSQL.core.agent import ReActAgent


class SQLQuerySkill(BaseSkill):
    def __init__(
        self, 
        settings: Settings, 
        rag_client: Optional[LightRAGClient] = None,
        auto_fix: bool = True,
        max_retries: int = 3
    ):
        self.settings = settings
        self.rag_client = rag_client
        self.auto_fix = auto_fix
        self.max_retries = max_retries
        self._sql_fixer: Optional[SQLFixer] = None
        self._react_agent: Optional[ReActAgent] = None
    
    @property
    def name(self) -> str:
        return "sql_query"
    
    @property
    def skill_type(self) -> SkillType:
        return SkillType.SQL_QUERY
    
    @property
    def description(self) -> str:
        return "处理数据库查询请求，将自然语言转换为 SQL 并执行（支持自动修正和 ReAct 推理）"
    
    @property
    def sql_fixer(self) -> SQLFixer:
        if self._sql_fixer is None:
            self._sql_fixer = SQLFixer(self.settings, max_retries=self.max_retries)
        return self._sql_fixer
    
    @property
    def react_agent(self) -> ReActAgent:
        if self._react_agent is None:
            self._react_agent = ReActAgent(
                self.settings, 
                max_iterations=self.settings.react_max_iterations
            )
        return self._react_agent
    
    async def execute(self, context: SkillContext) -> SkillResult:
        if not context.db_url:
            return SkillResult(
                success=False,
                skill_type=SkillType.SQL_QUERY,
                response="未设置数据库连接，请先配置数据库。",
                error="NO_DATABASE"
            )
        
        if self.settings.react_enabled:
            logger.info("[SQLQuerySkill] 使用 ReAct 模式执行查询")
            return await self._execute_with_react(context)
        else:
            logger.info("[SQLQuerySkill] 使用传统模式执行查询")
            return await self._execute_traditional(context)
    
    async def _execute_with_react(self, context: SkillContext) -> SkillResult:
        try:
            return await self.react_agent.execute(context.user_input, context)
        except Exception as e:
            logger.error(f"[SQLQuerySkill] ReAct 执行失败: {e}")
            return SkillResult(
                success=False,
                skill_type=SkillType.SQL_QUERY,
                response=f"ReAct 执行失败: {str(e)}",
                error="REACT_ERROR",
                data={"error_detail": str(e)}
            )
    
    async def _execute_traditional(self, context: SkillContext) -> SkillResult:
        schema_context = None
        if context.use_rag and self.rag_client:
            try:
                schema_context = await self.rag_client.retrieve_relevant_schema(
                    context.user_input, 
                    context.db_url
                )
                if schema_context:
                    logger.info(f"[SQLQuerySkill] RAG 检索到上下文 (长度: {len(schema_context)})")
            except Exception as e:
                logger.warning(f"[SQLQuerySkill] RAG 检索失败: {e}")
        
        try:
            sql = generate_sql(context.user_input, context.db_url, schema_context)
        except Exception as e:
            logger.error(f"[SQLQuerySkill] SQL 生成失败: {e}")
            return SkillResult(
                success=False,
                skill_type=SkillType.SQL_QUERY,
                response=f"无法生成 SQL 查询：{str(e)}",
                error="SQL_GENERATION_ERROR",
                data={"error_detail": str(e)}
            )
        
        if not is_readonly(sql):
            return SkillResult(
                success=False,
                skill_type=SkillType.SQL_QUERY,
                response="出于安全考虑，只允许执行只读查询（SELECT）。",
                error="SQL_NOT_ALLOWED",
                data={"sql": sql}
            )
        
        result = execute_sql(context.db_url, sql)
        
        corrections = []
        
        if not result["success"] and self.auto_fix:
            logger.info(f"[SQLQuerySkill] SQL 执行失败，尝试自动修正...")
            
            fix_result = await self._try_auto_fix(
                sql=sql,
                error_message=result["error"],
                db_url=context.db_url,
                schema_context=schema_context
            )
            
            if fix_result:
                sql = fix_result.sql
                result = execute_sql(context.db_url, sql)
                corrections = fix_result.attempts
                
                if result["success"]:
                    logger.info(f"[SQLQuerySkill] 自动修正成功")
                else:
                    logger.warning(f"[SQLQuerySkill] 自动修正后仍失败")
        
        if not result["success"]:
            return SkillResult(
                success=False,
                skill_type=SkillType.SQL_QUERY,
                response=f"SQL 执行失败：{result['error']}",
                error="SQL_EXECUTION_ERROR",
                data={
                    "sql": sql, 
                    "error": result["error"],
                    "corrections": corrections
                }
            )
        
        explanation = None
        if result["rows"]:
            result_sample = f"共 {len(result['rows'])} 条记录，前 5 条：\n"
            for row in result["rows"][:5]:
                result_sample += f"{row}\n"
            try:
                explanation = explain_result(context.user_input, sql, result_sample)
            except Exception:
                explanation = self._generate_simple_explanation(sql, result)
        else:
            explanation = "查询成功，但没有返回数据。"
        
        if corrections:
            explanation = self._add_correction_info(explanation, corrections)
        
        return SkillResult(
            success=True,
            skill_type=SkillType.SQL_QUERY,
            response=explanation or "查询完成。",
            data={
                "sql": sql,
                "result": result,
                "row_count": len(result.get("rows", [])),
                "corrections": corrections
            }
        )
    
    async def _try_auto_fix(
        self,
        sql: str,
        error_message: str,
        db_url: str,
        schema_context: Optional[str]
    ) -> Optional[FixResult]:
        if not schema_context:
            try:
                from NeurSQL.core.database_manager import DatabaseManager
                db_manager = DatabaseManager()
                schema_context = db_manager.get_schema(db_url)
            except Exception as e:
                logger.warning(f"[SQLQuerySkill] 无法获取 Schema: {e}")
                return None
        
        try:
            fix_result = await self.sql_fixer.fix_with_retry(
                sql=sql,
                error_message=error_message,
                db_url=db_url,
                schema_context=schema_context or "",
                max_retries=self.max_retries
            )
            return fix_result
        except Exception as e:
            logger.error(f"[SQLQuerySkill] 自动修正失败: {e}")
            return None
    
    def _generate_simple_explanation(self, sql: str, result: dict) -> str:
        row_count = len(result.get("rows", []))
        return f"查询返回了 {row_count} 条记录。"
    
    def _add_correction_info(self, explanation: str, corrections: List[dict]) -> str:
        if not corrections:
            return explanation
        
        correction_count = len(corrections)
        if correction_count == 1:
            correction = corrections[0]
            if correction.get("corrections"):
                fix_type = correction["corrections"][0].get("type", "unknown")
                return f"{explanation}\n\n💡 系统自动修正了 SQL（{fix_type}）"
        
        return f"{explanation}\n\n💡 系统自动修正了 SQL（共 {correction_count} 次尝试）"
    
    def get_correction_history(self, limit: int = 50) -> List[dict]:
        if self._sql_fixer:
            return self._sql_fixer.get_correction_history(limit)
        return []
    
    def get_correction_statistics(self) -> dict:
        if self._sql_fixer:
            return self._sql_fixer.get_statistics()
        return {
            "total_corrections": 0,
            "successful_corrections": 0,
            "failed_corrections": 0,
            "success_rate": 0.0,
            "avg_attempts": 0.0
        }
