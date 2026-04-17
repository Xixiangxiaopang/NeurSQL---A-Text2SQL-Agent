from typing import Optional, List
from pydantic import BaseModel, Field


class TableColumn(BaseModel):
    name: str = Field(description="字段名")
    alias: Optional[str] = Field(default=None, description="字段别名")


class SQLGenerationResult(BaseModel):
    sql: str = Field(description="生成的 SQL 语句")
    tables: List[str] = Field(description="使用的表名列表")
    columns: List[TableColumn] = Field(default_factory=list, description="查询的字段")
    confidence: float = Field(ge=0, le=1, description="置信度 0-1")
    reasoning: str = Field(description="生成理由")
    alternative_sql: Optional[str] = Field(default=None, description="备选 SQL")
    warnings: List[str] = Field(default_factory=list, description="警告信息")


class SQLFixResult(BaseModel):
    original_sql: str = Field(description="原始 SQL")
    fixed_sql: str = Field(description="修正后的 SQL")
    error_type: str = Field(description="错误类型")
    fix_description: str = Field(description="修正说明")
    confidence: float = Field(ge=0, le=1, description="修正置信度")


class IntentClassificationResult(BaseModel):
    intent: str = Field(description="意图类型: sql_query, chat, multi_step_query, data_analytics")
    confidence: float = Field(ge=0, le=1, description="分类置信度")
    reasoning: str = Field(description="分类理由")
    keywords: List[str] = Field(default_factory=list, description="关键词列表")


class SchemaLinkResult(BaseModel):
    tables: List[str] = Field(description="相关表名")
    columns: List[str] = Field(description="相关字段")
    relationships: List[str] = Field(default_factory=list, description="表关系")
    confidence: float = Field(ge=0, le=1, description="链接置信度")
