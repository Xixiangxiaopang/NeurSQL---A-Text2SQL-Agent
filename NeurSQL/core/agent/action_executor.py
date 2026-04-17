from typing import Optional, Any
from loguru import logger

from NeurSQL.config.settings import Settings
from NeurSQL.core.skills.base import SkillContext
from NeurSQL.core.sql_generator import generate_sql
from NeurSQL.core.executor import execute_sql, explain_result
from NeurSQL.core.safety import is_readonly
from NeurSQL.core.sql_fixer import SQLFixer, FixResult
from NeurSQL.core.agent.react_agent import ActionType, Observation, ReActContext


class ActionExecutor:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._sql_fixer: Optional[SQLFixer] = None
    
    @property
    def sql_fixer(self) -> SQLFixer:
        if self._sql_fixer is None:
            self._sql_fixer = SQLFixer(self.settings)
        return self._sql_fixer
    
    async def execute(
        self, 
        action: ActionType, 
        action_input: str,
        skill_context: SkillContext,
        react_context: ReActContext
    ) -> Observation:
        logger.info(f"[ActionExecutor] 执行行动: {action.value}, 输入: {action_input[:100] if action_input else 'None'}...")
        
        if action == ActionType.GENERATE_SQL:
            return await self._generate_sql(action_input or skill_context.user_input, skill_context, react_context)
        elif action == ActionType.FIX_SQL:
            return await self._fix_sql(action_input, skill_context, react_context)
        elif action == ActionType.EXECUTE_SQL:
            return await self._execute_sql(action_input, skill_context, react_context)
        elif action == ActionType.EXPLAIN_RESULT:
            return await self._explain_result(action_input, skill_context, react_context)
        else:
            return Observation(
                action=action,
                result="未知行动类型",
                success=False
            )
    
    async def _generate_sql(
        self, 
        question: str, 
        skill_context: SkillContext,
        react_context: ReActContext
    ) -> Observation:
        try:
            schema_context = None
            if skill_context.use_rag:
                try:
                    from NeurSQL.core.rag.client import LightRAGClient
                    rag_client = LightRAGClient(self.settings)
                    schema_context = await rag_client.retrieve_relevant_schema(
                        question, 
                        skill_context.db_url
                    )
                    if schema_context:
                        logger.info(f"[ActionExecutor] RAG 检索到上下文 (长度: {len(schema_context)})")
                except Exception as e:
                    logger.warning(f"[ActionExecutor] RAG 检索失败: {e}")
            
            sql = generate_sql(question, skill_context.db_url, schema_context)
            
            react_context.current_sql = sql
            
            return Observation(
                action=ActionType.GENERATE_SQL,
                result=f"成功生成 SQL: {sql}",
                success=True,
                data=sql
            )
        except Exception as e:
            logger.error(f"[ActionExecutor] SQL 生成失败: {e}")
            return Observation(
                action=ActionType.GENERATE_SQL,
                result=f"SQL 生成失败: {str(e)}",
                success=False,
                error=str(e)
            )
    
    async def _fix_sql(
        self, 
        error_info: str, 
        skill_context: SkillContext,
        react_context: ReActContext
    ) -> Observation:
        last_sql = react_context.current_sql or ""
        last_error = ""
        
        if react_context.observations:
            for obs in reversed(react_context.observations):
                if obs.action == ActionType.EXECUTE_SQL and not obs.success:
                    last_error = obs.error or obs.result
                    break
        
        if not last_sql:
            return Observation(
                action=ActionType.FIX_SQL,
                result="没有可修正的 SQL",
                success=False
            )
        
        try:
            from NeurSQL.core.database_manager import DatabaseManager
            db_manager = DatabaseManager()
            schema_context = db_manager.get_schema(skill_context.db_url)
            
            fix_result: FixResult = await self.sql_fixer.fix_with_retry(
                sql=last_sql,
                error_message=last_error or error_info,
                db_url=skill_context.db_url,
                schema_context=schema_context or "",
                max_retries=1
            )
            
            if fix_result.success:
                react_context.current_sql = fix_result.sql
                return Observation(
                    action=ActionType.FIX_SQL,
                    result=f"SQL 修正成功: {fix_result.sql}",
                    success=True,
                    data=fix_result.sql
                )
            else:
                return Observation(
                    action=ActionType.FIX_SQL,
                    result=f"SQL 修正失败: {fix_result.sql}",
                    success=False,
                    error=last_error
                )
        except Exception as e:
            logger.error(f"[ActionExecutor] SQL 修正异常: {e}")
            return Observation(
                action=ActionType.FIX_SQL,
                result=f"SQL 修正异常: {str(e)}",
                success=False,
                error=str(e)
            )
    
    async def _execute_sql(
        self, 
        sql: str, 
        skill_context: SkillContext,
        react_context: ReActContext
    ) -> Observation:
        sql_to_execute = sql or react_context.current_sql
        
        if not sql_to_execute:
            return Observation(
                action=ActionType.EXECUTE_SQL,
                result="没有可执行的 SQL",
                success=False
            )
        
        if not is_readonly(sql_to_execute):
            return Observation(
                action=ActionType.EXECUTE_SQL,
                result="SQL 不是只读查询，拒绝执行",
                success=False,
                error="SQL_NOT_ALLOWED"
            )
        
        result = execute_sql(skill_context.db_url, sql_to_execute)
        
        if result["success"]:
            row_count = len(result.get('rows', []))
            react_context.current_result = result
            
            return Observation(
                action=ActionType.EXECUTE_SQL,
                result=f"执行成功，返回 {row_count} 条记录",
                success=True,
                data=result
            )
        else:
            return Observation(
                action=ActionType.EXECUTE_SQL,
                result=f"执行失败: {result['error']}",
                success=False,
                error=result['error']
            )
    
    async def _explain_result(
        self, 
        question: str, 
        skill_context: SkillContext,
        react_context: ReActContext
    ) -> Observation:
        result = react_context.current_result
        sql = react_context.current_sql or ""
        
        if not result:
            return Observation(
                action=ActionType.EXPLAIN_RESULT,
                result="没有可解释的结果",
                success=False
            )
        
        try:
            rows = result.get('rows', [])
            row_count = len(rows)
            
            if row_count == 0:
                explanation = "查询成功，但没有返回数据。"
            else:
                result_sample = f"共 {row_count} 条记录，前 5 条：\n"
                for row in rows[:5]:
                    result_sample += f"{row}\n"
                
                explanation = explain_result(
                    question or skill_context.user_input, 
                    sql, 
                    result_sample
                )
            
            return Observation(
                action=ActionType.EXPLAIN_RESULT,
                result=explanation,
                success=True,
                data=explanation
            )
        except Exception as e:
            logger.error(f"[ActionExecutor] 解释生成失败: {e}")
            return Observation(
                action=ActionType.EXPLAIN_RESULT,
                result=f"解释生成失败: {str(e)}",
                success=False,
                error=str(e)
            )
