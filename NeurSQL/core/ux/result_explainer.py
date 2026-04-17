import json
import re
from typing import List, Optional
from loguru import logger

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from NeurSQL.config.settings import Settings
from NeurSQL.core.ux.models import Insight, EnhancedExplanation


RESULT_EXPLANATION_SYSTEM_PROMPT = """你是一个数据分析专家，擅长从数据中发现洞察并给出建议。"""


class ResultExplainer:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._llm: Optional[ChatOpenAI] = None
    
    @property
    def llm(self) -> ChatOpenAI:
        if self._llm is None:
            if not self.settings.openai_api_key:
                raise ValueError("API 密钥未配置")
            self._llm = ChatOpenAI(
                model=self.settings.llm_model,
                openai_api_key=self.settings.openai_api_key,
                openai_api_base=self.settings.openai_api_base,
                temperature=0.3
            )
        return self._llm
    
    async def explain(
        self,
        question: str,
        sql: str,
        result: dict,
        max_insights: int = 3
    ) -> EnhancedExplanation:
        rows = result.get('rows', [])
        columns = result.get('columns', [])
        
        sample_data = self._format_sample_data(rows[:10], columns)
        
        prompt = f"""
用户问题: {question}

执行的 SQL:
{sql}

查询结果:
- 总记录数: {len(rows)}
- 字段: {', '.join(columns)}
- 示例数据 (前10条):
{sample_data}

请分析查询结果，提供：
1. 结果摘要（简洁说明查询结果）
2. 数据洞察（发现的关键信息、趋势、异常等）
3. 行动建议（基于数据给出建议）
4. 后续问题（用户可能想进一步了解的问题）

请返回 JSON 格式：
{{
  "summary": "结果摘要",
  "insights": [
    {{
      "type": "trend|anomaly|comparison|summary",
      "title": "洞察标题",
      "description": "详细描述",
      "importance": "high|medium|low"
    }}
  ],
  "recommendations": ["建议1", "建议2"],
  "follow_up_questions": ["后续问题1", "后续问题2"]
}}
"""
        
        try:
            response = await self.llm.ainvoke([
                SystemMessage(content=RESULT_EXPLANATION_SYSTEM_PROMPT),
                HumanMessage(content=prompt)
            ])
            return self._parse_explanation(response.content)
        except Exception as e:
            logger.error(f"[ResultExplainer] 解释生成失败: {e}")
            return EnhancedExplanation(
                summary=f"查询返回了 {len(rows)} 条记录",
                insights=[],
                recommendations=[],
                follow_up_questions=[]
            )
    
    def _format_sample_data(self, rows: List, columns: List[str]) -> str:
        lines = []
        for row in rows[:10]:
            if isinstance(row, dict):
                lines.append(json.dumps(row, ensure_ascii=False))
            else:
                lines.append(str(row))
        return "\n".join(lines)
    
    def _parse_explanation(self, content: str) -> EnhancedExplanation:
        try:
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                insights = [Insight(**i) for i in data.get('insights', [])]
                return EnhancedExplanation(
                    summary=data.get('summary', ''),
                    insights=insights,
                    recommendations=data.get('recommendations', []),
                    follow_up_questions=data.get('follow_up_questions', [])
                )
        except Exception as e:
            logger.warning(f"[ResultExplainer] 解析解释失败: {e}")
        
        return EnhancedExplanation(
            summary=content[:500] if content else '',
            insights=[],
            recommendations=[],
            follow_up_questions=[]
        )
