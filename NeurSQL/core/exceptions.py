class DatabaseConnectionError(Exception):
    """数据库连接错误"""
    pass


class SchemaFetchError(Exception):
    """获取数据库 schema 错误"""
    pass


class SQLGenerationError(Exception):
    """SQL 生成错误"""
    pass


class SQLNotAllowedError(Exception):
    """SQL 操作不允许"""
    pass


class SQLExecutionError(Exception):
    """SQL 执行错误"""
    pass


class RAGUnavailableError(Exception):
    """RAG 服务不可用"""
    pass
