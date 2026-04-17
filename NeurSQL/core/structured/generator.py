from typing import Optional
from loguru import logger

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from NeurSQL.config.settings import Settings
from NeurSQL.core.structured.models import SQLGenerationResult, SQLFixResult


SQL_GENERATION_SYSTEM_PROMPT = """你是一个专业的 SQL 生成器。你的任务是根据用户问题和数据库结构生成准确的 SQL 查询。

要求：
1. 只生成 SELECT 查询，不允许修改数据
2. 使用标准 SQL 语法
3. 正确使用表别名
4. 添加适当的 WHERE 条件
5. 考虑性能优化

输出格式：
- sql: 生成的 SQL 语句
- tables: 使用的表名列表
- columns: 查询的字段列表
- confidence: 置信度 (0-1)
- reasoning: 生成理由
- alternative_sql: 备选方案（如果有）
- warnings: 警告信息（如果有）
"""

SQL_FIX_SYSTEM_PROMPT = """你是一个 SQL 修正专家。你的任务是分析 SQL 错误并生成修正后的 SQL。

常见错误类型：
1. 字段名错误：字段不存在或拼写错误
2. 表名错误：表不存在或拼写错误
3. 语法错误：SQL 语法不正确
4. 类型错误：数据类型不匹配

输出格式：
- original_sql: 原始 SQL
- fixed_sql: 修正后的 SQL
- error_type: 错误类型
- fix_description: 修正说明
- confidence: 修正置信度 (0-1)
"""


class StructuredSQLGenerator:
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
                temperature=0.1,
                request_timeout=60
            )
        return self._llm
    
    async def generate(
        self, 
        question: str, 
        schema: str,
        context: Optional[str] = None
    ) -> SQLGenerationResult:
        prompt = self._build_prompt(question, schema, context)
        
        try:
            structured_llm = self.llm.with_structured_output(SQLGenerationResult)
            result = await structured_llm.ainvoke([
                SystemMessage(content=SQL_GENERATION_SYSTEM_PROMPT),
                HumanMessage(content=prompt)
            ])
            return result
        except Exception as e:
            logger.error(f"[StructuredSQLGenerator] 生成失败: {e}")
            return SQLGenerationResult(
                sql="",
                tables=[],
                columns=[],
                confidence=0.0,
                reasoning=f"生成失败: {str(e)}",
                warnings=[str(e)]
            )
    
    async def fix(
        self,
        sql: str,
        error: str,
        schema: str
    ) -> SQLFixResult:
        prompt = f"""
原始 SQL:
{sql}

错误信息:
{error}

数据库 Schema:
{schema}

请分析错误原因并生成修正后的 SQL。
"""
        
        try:
            structured_llm = self.llm.with_structured_output(SQLFixResult)
            result = await structured_llm.ainvoke([
                SystemMessage(content=SQL_FIX_SYSTEM_PROMPT),
                HumanMessage(content=prompt)
            ])
            return result
        except Exception as e:
            logger.error(f"[StructuredSQLGenerator] 修正失败: {e}")
            return SQLFixResult(
                original_sql=sql,
                fixed_sql=sql,
                error_type="unknown",
                fix_description=f"修正失败: {str(e)}",
                confidence=0.0
            )
    
    def _build_prompt(self, question: str, schema: str, context: Optional[str]) -> str:
        prompt = f"""
数据库 Schema:
{schema}

用户问题:
{question}
"""
        if context:
            prompt += f"""
相关上下文:
{context}
"""
        return prompt
