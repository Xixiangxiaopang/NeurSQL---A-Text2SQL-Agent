from typing import Optional
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from NeurSQL.core.database_manager import DatabaseManager
from NeurSQL.core.exceptions import SQLGenerationError
from NeurSQL.config.settings import Settings
from loguru import logger


def generate_sql(question: str, db_url: str, schema_context: Optional[str] = None, compact_context: str = "") -> str:
    settings = Settings()
    
    if not settings.openai_api_key:
        raise SQLGenerationError(
            "API 密钥未配置。请在前端配置页面设置 LLM API Key，"
            "或编辑 ~/.NeurSQL/config.yaml 文件添加 openai_api_key。"
        )
    
    logger.info(f"加载配置: model={settings.llm_model}, api_base={settings.openai_api_base}")
    
    db_manager = DatabaseManager()
    logger.info("正在获取数据库 Schema...")
    full_schema = db_manager.get_schema(db_url)
    logger.info(f"获取了 Schema，长度: {len(full_schema)} 字符")
    
    prompt = _build_prompt(question, full_schema, schema_context, compact_context)
    
    logger.info(f"构建的提示词长度: {len(prompt)} 字符")
    
    llm = ChatOpenAI(
        model=settings.llm_model,
        openai_api_key=settings.openai_api_key,
        openai_api_base=settings.openai_api_base,
        temperature=0.1,
        request_timeout=60
    )
    
    try:
        logger.info("开始调用 LLM 生成 SQL...")
        response = llm.invoke([
            SystemMessage(content="你是一个 SQL 专家，擅长根据用户问题生成准确的 SQL 查询语句。"),
            HumanMessage(content=prompt)
        ])
        sql = response.content
        logger.info(f"LLM 返回结果: {sql}")
        
        sql = _clean_sql(sql)
        
        if not sql or not sql.strip():
            raise SQLGenerationError("模型未生成有效的 SQL")
        
        logger.info(f"生成的 SQL: {sql}")
        return sql.strip()
    except SQLGenerationError:
        raise
    except Exception as e:
        logger.error(f"LLM 调用失败: {str(e)}")
        raise SQLGenerationError(f"SQL 生成失败: {str(e)}")


def _build_prompt(question: str, full_schema: str, schema_context: Optional[str], compact_context: str = "") -> str:
    MAX_SCHEMA_LENGTH = 8000
    MAX_CONTEXT_LENGTH = 4000
    
    if len(full_schema) > MAX_SCHEMA_LENGTH:
        full_schema = full_schema[:MAX_SCHEMA_LENGTH] + "\n... (schema 已截断)"
    
    if schema_context and len(schema_context) > MAX_CONTEXT_LENGTH:
        schema_context = schema_context[:MAX_CONTEXT_LENGTH] + "\n... (上下文已截断)"
    
    prompt = f"""请根据以下信息生成 SQL 查询语句。

# 用户问题
{question}

# 数据库完整结构
{full_schema}
"""
    
    if compact_context:
        prompt += f"""
# 上下文状态（上次查询的关键信息）
{compact_context}

注意：这是上次查询的结构化信息，如果当前问题是追问或补充，请参考这些信息。
"""
    
    if schema_context:
        prompt += f"""
# 相关表的详细描述（来自知识库）
{schema_context}

请优先参考"相关表的详细描述"中的信息来理解表结构和业务含义。
"""
    
    prompt += """
# 要求
1. 只返回 SQL 语句，不要添加任何解释
2. 只使用 SELECT 查询
3. 使用标准 SQL 语法
4. 确保字段名和表名正确

SQL:
"""
    return prompt


def _clean_sql(sql: str) -> str:
    sql = sql.strip()
    if sql.startswith("```"):
        lines = sql.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        sql = "\n".join(lines).strip()
    return sql
