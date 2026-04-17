from typing import Optional


def build_enhanced_prompt(question: str, schema: str, context: Optional[str]) -> str:
    prompt = f"""你是一个 SQL 专家，根据以下信息生成正确的 SQL 查询。

# 数据库表结构：
{schema}

# 用户问题：
{question}

"""

    if context:
        prompt += f"""# 相关上下文：
{context}

"""

    prompt += "请生成符合数据库表结构的 SQL 查询语句，只返回 SQL 代码，不要添加任何解释。"

    return prompt
