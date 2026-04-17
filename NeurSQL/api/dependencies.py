from typing import Optional
from pathlib import Path
from NeurSQL.core.database_manager import DatabaseManager
from NeurSQL.core.rag.client import LightRAGClient
from NeurSQL.core.skills.skill_router import SkillRouter
from NeurSQL.core.session.session_manager import SessionManager
from NeurSQL.config.settings import Settings


_db_manager: Optional[DatabaseManager] = None
_rag_client: Optional[LightRAGClient] = None
_skill_router: Optional[SkillRouter] = None
_session_manager: Optional[SessionManager] = None
_settings: Optional[Settings] = None
_schema_parser = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def get_db_manager() -> DatabaseManager:
    global _db_manager
    if _db_manager is None:
        settings = get_settings()
        _db_manager = DatabaseManager()
        if settings.database_url:
            _db_manager.add("default", settings.database_url)
    return _db_manager


def get_rag_client() -> Optional[LightRAGClient]:
    return _rag_client


def get_skill_router() -> Optional[SkillRouter]:
    return _skill_router


def get_session_manager() -> SessionManager:
    global _session_manager
    if _session_manager is None:
        _session_manager = SessionManager()
    return _session_manager


def get_schema_parser():
    return _schema_parser


def reset_settings():
    global _settings
    _settings = None


def reset_clients():
    global _db_manager, _rag_client, _skill_router, _schema_parser
    _db_manager = None
    _rag_client = None
    _skill_router = None
    _schema_parser = None


async def initialize_rag():
    global _rag_client, _schema_parser, _skill_router
    
    settings = get_settings()
    
    if not settings.lightrag_enabled:
        print("RAG 未启用")
        _skill_router = SkillRouter(settings, None, get_session_manager())
        return
    
    from NeurSQL.core.rag.client import create_lightrag_client
    from NeurSQL.core.rag.schema_parser import SchemaParser
    
    state_file = Path(settings.lightrag_working_dir) / "schema_state.json"
    
    _rag_client = create_lightrag_client(settings.lightrag_working_dir, settings)
    _schema_parser = SchemaParser(settings, str(state_file), max_workers=10)
    
    try:
        db_manager = get_db_manager()
        db_url = db_manager.current_db()
        
        if db_url:
            await _rag_client.initialize_db(db_url)
            _rag_client.set_current_db(db_url)
            
            print("开始增量解析数据库 Schema...")
            
            changes = _schema_parser.detect_changes(db_url)
            print(f"  检测结果: 新增 {len(changes['new_tables'])} 个, "
                  f"修改 {len(changes['modified_tables'])} 个, "
                  f"删除 {len(changes['deleted_tables'])} 个, "
                  f"无变更 {len(changes['unchanged_tables'])} 个")
            
            table_schemas = await _schema_parser.parse_all_tables(db_url)
            print(f"  解析完成，共 {len(table_schemas)} 个表")
            
            print("开始增量索引 Schema 到 RAG...")
            await _rag_client.index_all_tables(table_schemas, db_url, "default")
            print("RAG 初始化完成")
        else:
            print("未配置数据库，RAG 初始化跳过")
            
    except Exception as e:
        print(f"RAG 初始化失败: {e}")
        import traceback
        traceback.print_exc()
    
    _skill_router = SkillRouter(settings, _rag_client, get_session_manager())
    print("Skill 路由器初始化完成")


async def initialize_rag_pipeline():
    global _rag_client, _schema_parser, _skill_router
    
    settings = get_settings()
    
    if not settings.lightrag_enabled:
        print("RAG 未启用")
        _skill_router = SkillRouter(settings, None, get_session_manager())
        return
    
    from NeurSQL.core.rag.client import create_lightrag_client
    from NeurSQL.core.rag.schema_parser import SchemaParser
    
    state_file = Path(settings.lightrag_working_dir) / "schema_state.json"
    
    _rag_client = create_lightrag_client(settings.lightrag_working_dir, settings)
    _schema_parser = SchemaParser(settings, str(state_file), max_workers=10)
    
    try:
        db_manager = get_db_manager()
        db_url = db_manager.current_db()
        
        if db_url:
            await _rag_client.initialize_db(db_url)
            _rag_client.set_current_db(db_url)
            
            print("开始流水线初始化（解析+索引并行）...")
            
            indexed_count = 0
            total_count = [0]
            
            async def on_table_parsed_and_indexed(ts):
                nonlocal indexed_count
                indexed_count += 1
                print(f"  [{indexed_count}] 完成: {ts.table_name}")
            
            table_schemas = await _schema_parser.parse_and_stream(
                db_url,
                on_table_parsed=lambda ts: None
            )
            total_count[0] = len(table_schemas)
            
            await _rag_client.index_table_streaming(
                table_schemas,
                db_url,
                "default",
                on_indexed=on_table_parsed_and_indexed
            )
            
            print(f"流水线初始化完成，共处理 {total_count[0]} 个表")
        else:
            print("未配置数据库，RAG 初始化跳过")
            
    except Exception as e:
        print(f"RAG 初始化失败: {e}")
        import traceback
        traceback.print_exc()
    
    _skill_router = SkillRouter(settings, _rag_client, get_session_manager())
    print("Skill 路由器初始化完成")


async def switch_database(db_url: str, db_name: str = "default"):
    global _rag_client, _schema_parser
    
    if _rag_client is None or _schema_parser is None:
        return False
    
    try:
        await _rag_client.initialize_db(db_url)
        _rag_client.set_current_db(db_url)
        
        changes = _schema_parser.detect_changes(db_url)
        
        if changes["new_tables"] or changes["modified_tables"]:
            print(f"检测到数据库变更，重新索引...")
            table_schemas = await _schema_parser.parse_all_tables(db_url)
            await _rag_client.index_all_tables(table_schemas, db_url, db_name)
        
        return True
    except Exception as e:
        print(f"切换数据库失败: {e}")
        return False


async def reindex_schema(force: bool = False):
    global _rag_client, _schema_parser
    
    if _rag_client is None or _schema_parser is None:
        return False
    
    try:
        db_manager = get_db_manager()
        db_url = db_manager.current_db()
        
        if db_url:
            table_schemas = await _schema_parser.parse_all_tables(db_url, force=force)
            await _rag_client.index_all_tables(table_schemas, db_url, "default")
            return True
    except Exception as e:
        print(f"重新索引失败: {e}")
    
    return False
