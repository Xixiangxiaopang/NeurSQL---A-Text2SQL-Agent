from typing import Dict, Any, List
from sqlalchemy import create_engine, text
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from NeurSQL.config.settings import Settings


def execute_sql(db_url: str, sql: str) -> Dict[str, Any]:
    try:
        engine = create_engine(db_url)
        with engine.connect() as conn:
            result = conn.execute(text(sql))
            columns = result.keys()
            rows = result.fetchall()
            
            rows_list = [list(row) for row in rows]
            
            return {
                "success": True,
                "columns": list(columns),
                "rows": rows_list,
                "error": ""
            }
    except Exception as e:
        return {
            "success": False,
            "columns": [],
            "rows": [],
            "error": str(e)
        }


def explain_result(question: str, sql: str, result_sample: str) -> str:
    settings = Settings()
    settings.load()
    
    if not settings.openai_api_key:
        return "API 密钥未配置。请在前端配置页面设置 LLM API Key，或编辑 ~/.NeurSQL/config.yaml 文件添加 openai_api_key。"
    
    llm = ChatOpenAI(
        model=settings.llm_model,
        openai_api_key=settings.openai_api_key,
        openai_api_base=settings.openai_api_base
    )
    
    prompt_text = f"""用户问题：{question}
执行的 SQL：{sql}
查询结果（示例）：{result_sample}
请用简洁的中文解释这个查询结果。
"""
    
    prompt = ChatPromptTemplate.from_template(prompt_text)
    
    chain = (
        {"question": lambda x: x}
        | prompt
        | llm
        | StrOutputParser()
    )
    
    try:
        explanation = chain.invoke(question)
        return explanation
    except Exception as e:
        return f"解释生成失败: {str(e)}"
