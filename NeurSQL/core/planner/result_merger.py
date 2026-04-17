from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from loguru import logger
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from NeurSQL.config.settings import Settings
from NeurSQL.core.planner.models import StepResult, ExecutionPlan


@dataclass
class MergedResult:
    success: bool
    data: Dict[str, Any]
    explanation: str
    step_summaries: List[dict]
    total_time_ms: int


RESULT_MERGE_PROMPT = """请根据以下多个查询步骤的结果，生成一个综合性的回答。

## 用户问题
{question}

## 查询步骤和结果
{step_results}

## 要求
1. 整合所有步骤的关键发现
2. 解释数据之间的关系
3. 提供清晰的结论
4. 使用自然语言表达
5. 不要提及技术细节（如 SQL、步骤 ID 等）

综合回答:"""


class ResultMerger:
    """
    结果合并器
    
    职责：
    1. 合并多个步骤的结果
    2. 生成综合解释
    3. 格式化最终输出
    """
    
    def __init__(self, settings: Settings):
        self.settings = settings
        self._llm: Optional[ChatOpenAI] = None
    
    @property
    def llm(self) -> ChatOpenAI:
        if self._llm is None:
            if not self.settings.openai_api_key:
                raise ValueError(
                    "API 密钥未配置。请在前端配置页面设置 LLM API Key，"
                    "或编辑 ~/.NeurSQL/config.yaml 文件添加 openai_api_key。"
                )
            self._llm = ChatOpenAI(
                model=self.settings.llm_model,
                openai_api_key=self.settings.openai_api_key,
                openai_api_base=self.settings.openai_api_base,
                temperature=0.3
            )
        return self._llm
    
    async def merge(
        self, 
        question: str, 
        step_results: List[StepResult],
        plan: ExecutionPlan
    ) -> MergedResult:
        if not step_results:
            return MergedResult(
                success=False,
                data={},
                explanation="没有执行任何步骤",
                step_summaries=[],
                total_time_ms=0
            )
        
        total_time_ms = sum(r.execution_time_ms for r in step_results)
        
        all_success = all(r.success for r in step_results)
        
        step_summaries = self._create_step_summaries(step_results, plan)
        
        if len(step_results) == 1:
            explanation = self._generate_single_step_explanation(
                question, step_results[0]
            )
        else:
            explanation = await self._generate_multi_step_explanation(
                question, step_results
            )
        
        merged_data = self._extract_key_data(step_results)
        
        return MergedResult(
            success=all_success,
            data=merged_data,
            explanation=explanation,
            step_summaries=step_summaries,
            total_time_ms=total_time_ms
        )
    
    def _create_step_summaries(
        self, 
        step_results: List[StepResult],
        plan: ExecutionPlan
    ) -> List[dict]:
        step_map = {s.step_id: s for s in plan.steps}
        
        summaries = []
        for result in step_results:
            step = step_map.get(result.step_id)
            summary = {
                "step_id": result.step_id,
                "description": step.description if step else "",
                "sql": result.sql,
                "success": result.success,
                "row_count": len(result.result.get("rows", [])) if result.success else 0,
                "execution_time_ms": result.execution_time_ms,
                "error": result.error if not result.success else None
            }
            summaries.append(summary)
        
        return summaries
    
    def _generate_single_step_explanation(
        self, 
        question: str, 
        step_result: StepResult
    ) -> str:
        if not step_result.success:
            return f"查询失败：{step_result.error}"
        
        rows = step_result.result.get("rows", [])
        row_count = len(rows)
        
        if row_count == 0:
            return "查询成功，但没有找到符合条件的数据。"
        
        explanation = f"查询返回了 {row_count} 条记录。\n\n"
        
        if row_count <= 5:
            explanation += "结果如下：\n"
            for i, row in enumerate(rows, 1):
                if isinstance(row, dict):
                    row_str = ", ".join(f"{k}: {v}" for k, v in row.items())
                else:
                    row_str = str(row)
                explanation += f"{i}. {row_str}\n"
        else:
            explanation += "前 5 条记录：\n"
            for i, row in enumerate(rows[:5], 1):
                if isinstance(row, dict):
                    row_str = ", ".join(f"{k}: {v}" for k, v in row.items())
                else:
                    row_str = str(row)
                explanation += f"{i}. {row_str}\n"
        
        return explanation
    
    async def _generate_multi_step_explanation(
        self, 
        question: str, 
        step_results: List[StepResult]
    ) -> str:
        step_results_text = self._format_step_results(step_results)
        
        prompt = RESULT_MERGE_PROMPT.format(
            question=question,
            step_results=step_results_text
        )
        
        try:
            response = self.llm.invoke([
                SystemMessage(content="你是一个数据分析专家，擅长整合多个查询结果并生成清晰的解释。"),
                HumanMessage(content=prompt)
            ])
            
            return response.content.strip()
            
        except Exception as e:
            logger.error(f"[ResultMerger] 生成解释失败: {e}")
            return self._fallback_explanation(step_results)
    
    def _format_step_results(self, step_results: List[StepResult]) -> str:
        lines = []
        
        for result in step_results:
            lines.append(f"### 步骤 {result.step_id}")
            lines.append(f"执行 SQL: {result.sql}")
            lines.append(f"执行状态: {'成功' if result.success else '失败'}")
            
            if result.success:
                rows = result.result.get("rows", [])
                row_count = len(rows)
                lines.append(f"返回记录数: {row_count}")
                
                if row_count > 0:
                    lines.append("结果预览:")
                    for i, row in enumerate(rows[:3], 1):
                        if isinstance(row, dict):
                            row_str = ", ".join(f"{k}={v}" for k, v in row.items())
                        else:
                            row_str = str(row)
                        lines.append(f"  {i}. {row_str}")
                    if row_count > 3:
                        lines.append(f"  ... 还有 {row_count - 3} 条记录")
            else:
                lines.append(f"错误信息: {result.error}")
            
            lines.append("")
        
        return "\n".join(lines)
    
    def _extract_key_data(self, step_results: List[StepResult]) -> Dict[str, Any]:
        key_data = {
            "total_steps": len(step_results),
            "successful_steps": sum(1 for r in step_results if r.success),
            "failed_steps": sum(1 for r in step_results if not r.success),
            "total_rows": sum(
                len(r.result.get("rows", [])) 
                for r in step_results 
                if r.success
            )
        }
        
        for result in step_results:
            if result.success and result.result.get("rows"):
                key_data[f"step_{result.step_id}_rows"] = result.result["rows"]
                key_data[f"step_{result.step_id}_columns"] = result.result.get("columns", [])
        
        return key_data
    
    def _fallback_explanation(self, step_results: List[StepResult]) -> str:
        successful = sum(1 for r in step_results if r.success)
        total = len(step_results)
        
        explanation = f"执行了 {total} 个查询步骤，其中 {successful} 个成功。\n\n"
        
        for result in step_results:
            if result.success:
                rows = result.result.get("rows", [])
                explanation += f"步骤 {result.step_id}: 返回 {len(rows)} 条记录\n"
            else:
                explanation += f"步骤 {result.step_id}: 执行失败 - {result.error}\n"
        
        return explanation
