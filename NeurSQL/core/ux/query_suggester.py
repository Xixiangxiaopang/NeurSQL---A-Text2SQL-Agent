import json
import re
from typing import List, Optional
from loguru import logger

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from NeurSQL.config.settings import Settings
from NeurSQL.core.database_manager import DatabaseManager
from NeurSQL.core.ux.models import Suggestion


QUERY_SUGGESTION_SYSTEM_PROMPT = """你是一个查询优化专家，帮助用户改进问题表达。"""


class QuerySuggester:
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
    
    async def suggest(self, question: str, schema: str) -> List[Suggestion]:
        prompt = f"""
用户问题: {question}

数据库结构:
{schema}

请分析用户问题，如果存在以下情况，提供建议：
1. 问题模糊，需要澄清
2. 有更好的表达方式
3. 可以添加更多条件来缩小范围

请返回 JSON 格式的建议列表：
[
  {{
    "type": "clarification|alternative|refinement",
    "question": "建议的问题",
    "description": "建议说明",
    "confidence": 0.8
  }}
]

如果没有建议，返回空列表 []。
"""
        
        try:
            response = await self.llm.ainvoke([
                SystemMessage(content=QUERY_SUGGESTION_SYSTEM_PROMPT),
                HumanMessage(content=prompt)
            ])
            return self._parse_suggestions(response.content)
        except Exception as e:
            logger.error(f"[QuerySuggester] 建议生成失败: {e}")
            return []
    
    def _parse_suggestions(self, content: str) -> List[Suggestion]:
        try:
            json_match = re.search(r'\[.*\]', content, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                return [Suggestion(**item) for item in data]
        except Exception as e:
            logger.warning(f"[QuerySuggester] 解析建议失败: {e}")
        
        return []
