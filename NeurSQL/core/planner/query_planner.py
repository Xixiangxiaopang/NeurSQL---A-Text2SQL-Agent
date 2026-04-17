from typing import Optional, List
from dataclasses import dataclass
import json
import uuid
from loguru import logger
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from NeurSQL.config.settings import Settings
from NeurSQL.core.planner.models import ExecutionPlan, ExecutionStep, QueryComplexity


PLAN_GENERATION_PROMPT = """你是一个 SQL 查询规划专家。请分析以下问题并生成执行计划。

## 用户问题
{question}

## 数据库 Schema
{schema_context}

## 历史上下文
{history}

## 要求
1. 分析问题是否需要分解为多个步骤
2. 如果需要分解，生成每个步骤的 SQL
3. 标注步骤之间的依赖关系
4. 以 JSON 格式返回执行计划

## 输出格式
{{
    "complexity": "simple/moderate/complex/very_complex",
    "needs_decomposition": true/false,
    "reasoning": "分析过程说明",
    "steps": [
        {{
            "step_id": 1,
            "description": "步骤描述",
            "sql": "SQL 语句",
            "dependencies": [],
            "expected_output": "预期输出描述",
            "variables": {{}}
        }}
    ],
    "merge_strategy": "sequential/parallel/custom"
}}

## 复杂度判断标准
- simple: 单表查询，无子查询
- moderate: 多表 JOIN，简单聚合
- complex: 需要子查询，多步计算（如：先计算平均值，再筛选高于平均值的记录）
- very_complex: 多个独立子问题，需要合并结果

## 示例

问题: "找出比平均销售额高的门店"
分析: 需要先计算平均销售额，再用这个值筛选门店
输出:
{{
    "complexity": "complex",
    "needs_decomposition": true,
    "reasoning": "需要先计算平均销售额，然后筛选高于平均值的门店",
    "steps": [
        {{
            "step_id": 1,
            "description": "计算所有门店的平均销售额",
            "sql": "SELECT AVG(sales) as avg_sales FROM stores",
            "dependencies": [],
            "expected_output": "单个数值",
            "variables": {{}}
        }},
        {{
            "step_id": 2,
            "description": "查询高于平均销售额的门店",
            "sql": "SELECT * FROM stores WHERE sales > {{{{step_1.result.rows[0].avg_sales}}}}",
            "dependencies": [1],
            "expected_output": "门店列表",
            "variables": {{"avg_sales": "step_1.result.rows[0].avg_sales"}}
        }}
    ],
    "merge_strategy": "sequential"
}}

请分析并生成执行计划。"""


class QueryPlanner:
    """
    查询规划器
    
    职责：
    1. 分析查询复杂度
    2. 生成执行计划
    3. 识别步骤依赖关系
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
                temperature=0.1
            )
        return self._llm
    
    async def analyze_complexity(self, question: str, schema_context: str) -> QueryComplexity:
        complexity_keywords = {
            QueryComplexity.VERY_COMPLEX: [
                "对比", "比较", "分别", "同时", "以及", "并且",
                "找出...后", "...后", "然后"
            ],
            QueryComplexity.COMPLEX: [
                "比平均", "高于", "低于", "超过", "不足",
                "最大值后", "最小值后", "排名前", "排名后",
                "百分比", "占比", "增长率"
            ],
            QueryComplexity.MODERATE: [
                "关联", "连接", "JOIN", "join",
                "统计", "汇总", "分组", "GROUP BY",
                "每个", "各个", "各"
            ]
        }
        
        question_lower = question.lower()
        
        for complexity, keywords in complexity_keywords.items():
            for keyword in keywords:
                if keyword.lower() in question_lower:
                    return complexity
        
        return QueryComplexity.SIMPLE
    
    async def create_plan(
        self, 
        question: str, 
        schema_context: str,
        history: str = ""
    ) -> ExecutionPlan:
        complexity = await self.analyze_complexity(question, schema_context)
        
        if complexity == QueryComplexity.SIMPLE:
            return self._create_simple_plan(question, complexity)
        
        prompt = PLAN_GENERATION_PROMPT.format(
            question=question,
            schema_context=schema_context[:3000],
            history=history or "无历史上下文"
        )
        
        try:
            response = self.llm.invoke([
                SystemMessage(content="你是一个 SQL 查询规划专家，只返回 JSON 格式的执行计划。"),
                HumanMessage(content=prompt)
            ])
            
            plan = self._parse_plan_response(response.content, question, complexity)
            
            if self._validate_plan(plan):
                return plan
            else:
                logger.warning("[QueryPlanner] 计划验证失败，返回简单计划")
                return self._create_simple_plan(question, complexity)
                
        except Exception as e:
            logger.error(f"[QueryPlanner] 生成计划失败: {e}")
            return self._create_simple_plan(question, complexity)
    
    def _create_simple_plan(self, question: str, complexity: QueryComplexity) -> ExecutionPlan:
        return ExecutionPlan(
            plan_id=f"plan_{uuid.uuid4().hex[:8]}",
            question=question,
            complexity=complexity,
            steps=[],
            estimated_time_ms=100,
            requires_merge=False
        )
    
    def _parse_plan_response(self, response: str, question: str, complexity: QueryComplexity) -> ExecutionPlan:
        try:
            json_str = response
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0]
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0]
            
            data = json.loads(json_str.strip())
            
            steps = []
            for step_data in data.get("steps", []):
                step = ExecutionStep(
                    step_id=step_data.get("step_id", len(steps) + 1),
                    description=step_data.get("description", ""),
                    sql=step_data.get("sql", ""),
                    dependencies=step_data.get("dependencies", []),
                    expected_output=step_data.get("expected_output", ""),
                    variables=step_data.get("variables", {})
                )
                steps.append(step)
            
            return ExecutionPlan(
                plan_id=f"plan_{uuid.uuid4().hex[:8]}",
                question=question,
                complexity=complexity,
                steps=steps,
                estimated_time_ms=len(steps) * 200,
                requires_merge=len(steps) > 1,
                merge_strategy=data.get("merge_strategy", "sequential")
            )
            
        except json.JSONDecodeError as e:
            logger.error(f"[QueryPlanner] JSON 解析失败: {e}")
            return self._create_simple_plan(question, complexity)
    
    def _validate_plan(self, plan: ExecutionPlan) -> bool:
        if not plan.steps:
            return True
        
        step_ids = {s.step_id for s in plan.steps}
        
        for step in plan.steps:
            for dep in step.dependencies:
                if dep not in step_ids:
                    logger.warning(f"[QueryPlanner] 步骤 {step.step_id} 的依赖 {dep} 不存在")
                    return False
        
        visited = set()
        temp_visited = set()
        
        def has_cycle(step_id: int) -> bool:
            if step_id in temp_visited:
                return True
            if step_id in visited:
                return False
            
            temp_visited.add(step_id)
            
            for step in plan.steps:
                if step.step_id == step_id:
                    for dep in step.dependencies:
                        if has_cycle(dep):
                            return True
            
            temp_visited.remove(step_id)
            visited.add(step_id)
            return False
        
        for step in plan.steps:
            if has_cycle(step.step_id):
                logger.warning("[QueryPlanner] 检测到循环依赖")
                return False
        
        return True
    
    def needs_decomposition(self, plan: ExecutionPlan) -> bool:
        return len(plan.steps) > 1
