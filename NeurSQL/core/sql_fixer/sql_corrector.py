from typing import Optional, List
from dataclasses import dataclass
import re
from loguru import logger

from NeurSQL.config.settings import Settings
from NeurSQL.core.sql_fixer.error_analyzer import ErrorAnalysis, ErrorType
from NeurSQL.core.sql_fixer.schema_matcher import SchemaMatcher


@dataclass
class CorrectionResult:
    original_sql: str
    corrected_sql: str
    corrections: List[dict]
    confidence: float


class SQLCorrector:
    """
    SQL 修正器
    
    职责：
    1. 根据错误分析结果修正 SQL
    2. 使用 LLM 进行智能修正
    3. 应用规则修正（快速路径）
    """
    
    SQL_CORRECTION_PROMPT = """你是一个 SQL 修正专家。请根据错误信息修正以下 SQL。

## 原始 SQL
{sql}

## 错误信息
{error_message}

## 错误分析
错误类型: {error_type}
{error_details}

## 数据库 Schema
{schema_context}

## 修正建议
{suggestions}

## 要求
1. 只返回修正后的 SQL，不要添加任何解释
2. 保持原有查询意图
3. 使用正确的字段名和表名

修正后的 SQL:"""
    
    def __init__(self, settings: Settings, schema_matcher: SchemaMatcher):
        self.settings = settings
        self.schema_matcher = schema_matcher
        self._llm = None
    
    @property
    def llm(self):
        if self._llm is None:
            if not self.settings.openai_api_key:
                raise ValueError(
                    "API 密钥未配置。请在前端配置页面设置 LLM API Key，"
                    "或编辑 ~/.NeurSQL/config.yaml 文件添加 openai_api_key。"
                )
            from langchain_openai import ChatOpenAI
            self._llm = ChatOpenAI(
                model=self.settings.llm_model,
                openai_api_key=self.settings.openai_api_key,
                openai_api_base=self.settings.openai_api_base,
                temperature=0.1
            )
        return self._llm
    
    async def correct(
        self, 
        sql: str, 
        error_analysis: ErrorAnalysis,
        schema_context: str
    ) -> CorrectionResult:
        logger.info(f"[SQLCorrector] 开始修正 SQL, 错误类型: {error_analysis.error_type.value}")
        
        rule_result = self._try_rule_based_correction(sql, error_analysis)
        
        if rule_result:
            logger.info("[SQLCorrector] 规则修正成功")
            return rule_result
        
        llm_result = await self._llm_based_correction(sql, error_analysis, schema_context)
        return llm_result
    
    def _try_rule_based_correction(
        self, 
        sql: str, 
        error_analysis: ErrorAnalysis
    ) -> Optional[CorrectionResult]:
        if error_analysis.error_type == ErrorType.COLUMN_NOT_FOUND:
            return self._fix_column_error(sql, error_analysis)
        
        elif error_analysis.error_type == ErrorType.TABLE_NOT_FOUND:
            return self._fix_table_error(sql, error_analysis)
        
        elif error_analysis.error_type == ErrorType.SYNTAX_ERROR:
            return self._fix_syntax_error(sql, error_analysis)
        
        return None
    
    def _fix_column_error(self, sql: str, error_analysis: ErrorAnalysis) -> Optional[CorrectionResult]:
        if not error_analysis.extracted_name:
            return None
        
        similar_columns = self.schema_matcher.find_similar_column(error_analysis.extracted_name)
        
        if not similar_columns:
            return None
        
        best_match = similar_columns[0]
        
        if best_match.similarity < 0.5:
            return None
        
        corrected_sql = self._replace_identifier(sql, error_analysis.extracted_name, best_match.matched)
        
        return CorrectionResult(
            original_sql=sql,
            corrected_sql=corrected_sql,
            corrections=[{
                "type": "column_rename",
                "old_value": error_analysis.extracted_name,
                "new_value": best_match.matched,
                "similarity": best_match.similarity
            }],
            confidence=best_match.similarity
        )
    
    def _fix_table_error(self, sql: str, error_analysis: ErrorAnalysis) -> Optional[CorrectionResult]:
        if not error_analysis.extracted_name:
            return None
        
        similar_tables = self.schema_matcher.find_similar_table(error_analysis.extracted_name)
        
        if not similar_tables:
            return None
        
        best_match = similar_tables[0]
        
        if best_match.similarity < 0.5:
            return None
        
        corrected_sql = self._replace_identifier(sql, error_analysis.extracted_name, best_match.matched)
        
        return CorrectionResult(
            original_sql=sql,
            corrected_sql=corrected_sql,
            corrections=[{
                "type": "table_rename",
                "old_value": error_analysis.extracted_name,
                "new_value": best_match.matched,
                "similarity": best_match.similarity
            }],
            confidence=best_match.similarity
        )
    
    def _fix_syntax_error(self, sql: str, error_analysis: ErrorAnalysis) -> Optional[CorrectionResult]:
        common_typos = {
            'SELCT': 'SELECT',
            'SELET': 'SELECT',
            'SELEC': 'SELECT',
            'FORM': 'FROM',
            'FOM': 'FROM',
            'WHER': 'WHERE',
            'WHEER': 'WHERE',
            'AN': 'AND',
            'ADN': 'AND',
            'RO': 'OR',
            'ODER': 'ORDER',
            'ORDE': 'ORDER',
            'GROPU': 'GROUP',
            'GRUOP': 'GROUP',
            'GROP': 'GROUP',
            'BYY': 'BY',
        }
        
        corrected_sql = sql
        corrections = []
        
        for typo, correct in common_typos.items():
            pattern = r'\b' + typo + r'\b'
            if re.search(pattern, sql, re.IGNORECASE):
                corrected_sql = re.sub(pattern, correct, corrected_sql, flags=re.IGNORECASE)
                corrections.append({
                    "type": "typo_fix",
                    "old_value": typo,
                    "new_value": correct
                })
        
        if corrections:
            return CorrectionResult(
                original_sql=sql,
                corrected_sql=corrected_sql,
                corrections=corrections,
                confidence=0.9
            )
        
        return None
    
    def _replace_identifier(self, sql: str, old_name: str, new_name: str) -> str:
        patterns = [
            (rf'\b{re.escape(old_name)}\b', new_name),
            (rf'`{re.escape(old_name)}`', f'`{new_name}`'),
            (rf'"{re.escape(old_name)}"', f'"{new_name}"'),
            (rf"'{re.escape(old_name)}'", f"'{new_name}'"),
            (rf'\[{re.escape(old_name)}\]', f'[{new_name}]'),
        ]
        
        result = sql
        for pattern, replacement in patterns:
            result = re.sub(pattern, replacement, result, flags=re.IGNORECASE)
        
        return result
    
    async def _llm_based_correction(
        self, 
        sql: str, 
        error_analysis: ErrorAnalysis,
        schema_context: str
    ) -> CorrectionResult:
        from langchain_core.messages import HumanMessage, SystemMessage
        
        error_details = f"提取的错误名称: {error_analysis.extracted_name}" if error_analysis.extracted_name else ""
        suggestions = "\n".join(f"- {s}" for s in error_analysis.suggested_fixes) if error_analysis.suggested_fixes else "无"
        
        prompt = self.SQL_CORRECTION_PROMPT.format(
            sql=sql,
            error_message=error_analysis.error_message,
            error_type=error_analysis.error_type.value,
            error_details=error_details,
            schema_context=schema_context[:2000],
            suggestions=suggestions
        )
        
        try:
            response = self.llm.invoke([
                SystemMessage(content="你是一个 SQL 修正专家，只返回修正后的 SQL。"),
                HumanMessage(content=prompt)
            ])
            
            corrected_sql = response.content.strip()
            corrected_sql = self._clean_sql(corrected_sql)
            
            return CorrectionResult(
                original_sql=sql,
                corrected_sql=corrected_sql,
                corrections=[{
                    "type": "llm_correction",
                    "method": "llm_based"
                }],
                confidence=0.7
            )
            
        except Exception as e:
            logger.error(f"[SQLCorrector] LLM 修正失败: {e}")
            return CorrectionResult(
                original_sql=sql,
                corrected_sql=sql,
                corrections=[],
                confidence=0.0
            )
    
    def _clean_sql(self, sql: str) -> str:
        sql = sql.strip()
        if sql.startswith("```"):
            lines = sql.split("\n")
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            sql = "\n".join(lines).strip()
        return sql
