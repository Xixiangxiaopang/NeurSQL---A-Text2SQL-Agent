from typing import Optional, List
from loguru import logger

from NeurSQL.config.settings import Settings
from NeurSQL.core.skills.base import BaseSkill, SkillContext, SkillResult, SkillType
from NeurSQL.core.rag.client import LightRAGClient
from NeurSQL.core.planner.query_planner import QueryPlanner
from NeurSQL.core.planner.step_executor import StepExecutor
from NeurSQL.core.planner.result_merger import ResultMerger
from NeurSQL.core.planner.models import ExecutionPlan, QueryComplexity


class MultiStepSkill(BaseSkill):
    """
    多步查询技能
    
    处理需要分解执行的复杂查询
    """
    
    def __init__(
        self, 
        settings: Settings, 
        rag_client: Optional[LightRAGClient] = None,
        max_steps: int = 5,
        max_parallel: int = 3
    ):
        self.settings = settings
        self.rag_client = rag_client
        self.max_steps = max_steps
        self.max_parallel = max_parallel
        self.planner = QueryPlanner(settings)
        self.merger = ResultMerger(settings)
    
    @property
    def name(self) -> str:
        return "multi_step_query"
    
    @property
    def skill_type(self) -> SkillType:
        return SkillType.MULTI_STEP_QUERY
    
    @property
    def description(self) -> str:
        return "处理需要多步执行的复杂查询，支持依赖关系和变量传递"
    
    async def execute(self, context: SkillContext) -> SkillResult:
        if not context.db_url:
            return SkillResult(
                success=False,
                skill_type=SkillType.MULTI_STEP_QUERY,
                response="未设置数据库连接，请先配置数据库。",
                error="NO_DATABASE"
            )
        
        schema_context = await self._get_schema_context(context)
        
        plan = await self.planner.create_plan(
            question=context.user_input,
            schema_context=schema_context,
            history=context.history
        )
        
        if not self._should_use_multi_step(plan):
            logger.info("[MultiStepSkill] 查询不需要分解，回退到简单查询")
            return await self._fallback_to_simple_query(context, schema_context)
        
        logger.info(f"[MultiStepSkill] 执行计划: {plan.plan_id}, 步骤数: {len(plan.steps)}")
        
        executor = StepExecutor(context.db_url, max_parallel=self.max_parallel)
        
        try:
            step_results = await executor.execute_plan(plan)
            
            merged_result = await self.merger.merge(
                question=context.user_input,
                step_results=step_results,
                plan=plan
            )
            
            return SkillResult(
                success=merged_result.success,
                skill_type=SkillType.MULTI_STEP_QUERY,
                response=merged_result.explanation,
                data={
                    "plan_id": plan.plan_id,
                    "complexity": plan.complexity.value,
                    "step_count": len(plan.steps),
                    "step_summaries": merged_result.step_summaries,
                    "total_time_ms": merged_result.total_time_ms,
                    "merged_data": merged_result.data
                }
            )
            
        except Exception as e:
            logger.error(f"[MultiStepSkill] 执行失败: {e}")
            return SkillResult(
                success=False,
                skill_type=SkillType.MULTI_STEP_QUERY,
                response=f"多步查询执行失败：{str(e)}",
                error="MULTI_STEP_EXECUTION_ERROR",
                data={"plan_id": plan.plan_id}
            )
    
    async def _get_schema_context(self, context: SkillContext) -> str:
        if context.use_rag and self.rag_client:
            try:
                schema_context = await self.rag_client.retrieve_relevant_schema(
                    context.user_input, 
                    context.db_url
                )
                if schema_context:
                    return schema_context
            except Exception as e:
                logger.warning(f"[MultiStepSkill] RAG 检索失败: {e}")
        
        try:
            from NeurSQL.core.database_manager import DatabaseManager
            db_manager = DatabaseManager()
            return db_manager.get_schema(context.db_url)
        except Exception as e:
            logger.warning(f"[MultiStepSkill] 获取 Schema 失败: {e}")
            return ""
    
    def _should_use_multi_step(self, plan: ExecutionPlan) -> bool:
        if not plan.steps:
            return False
        
        if len(plan.steps) > self.max_steps:
            logger.warning(f"[MultiStepSkill] 步骤数 {len(plan.steps)} 超过限制 {self.max_steps}")
            return False
        
        return True
    
    async def _fallback_to_simple_query(
        self, 
        context: SkillContext,
        schema_context: str
    ) -> SkillResult:
        from NeurSQL.core.sql_generator import generate_sql
        from NeurSQL.core.executor import execute_sql
        from NeurSQL.core.safety import is_readonly
        
        try:
            sql = generate_sql(context.user_input, context.db_url, schema_context)
        except Exception as e:
            return SkillResult(
                success=False,
                skill_type=SkillType.MULTI_STEP_QUERY,
                response=f"无法生成 SQL 查询：{str(e)}",
                error="SQL_GENERATION_ERROR"
            )
        
        if not is_readonly(sql):
            return SkillResult(
                success=False,
                skill_type=SkillType.MULTI_STEP_QUERY,
                response="出于安全考虑，只允许执行只读查询（SELECT）。",
                error="SQL_NOT_ALLOWED",
                data={"sql": sql}
            )
        
        result = execute_sql(context.db_url, sql)
        
        if not result["success"]:
            return SkillResult(
                success=False,
                skill_type=SkillType.MULTI_STEP_QUERY,
                response=f"SQL 执行失败：{result['error']}",
                error="SQL_EXECUTION_ERROR",
                data={"sql": sql, "error": result["error"]}
            )
        
        rows = result.get("rows", [])
        row_count = len(rows)
        
        if row_count == 0:
            explanation = "查询成功，但没有找到符合条件的数据。"
        else:
            explanation = f"查询返回了 {row_count} 条记录。"
        
        return SkillResult(
            success=True,
            skill_type=SkillType.MULTI_STEP_QUERY,
            response=explanation,
            data={
                "sql": sql,
                "result": result,
                "row_count": row_count,
                "complexity": "simple"
            }
        )
