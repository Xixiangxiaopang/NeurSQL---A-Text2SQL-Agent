import sqlparse


WRITE_KEYWORDS = {'INSERT', 'UPDATE', 'DELETE', 'DROP', 'CREATE', 'ALTER', 'TRUNCATE', 'REPLACE'}


def is_readonly(sql: str) -> bool:
    """检查 SQL 是否为只读操作"""
    parsed = sqlparse.parse(sql.upper())
    for stmt in parsed:
        for token in stmt.tokens:
            if token.is_whitespace:
                continue
            if token.value in WRITE_KEYWORDS:
                return False
            break
    return True
