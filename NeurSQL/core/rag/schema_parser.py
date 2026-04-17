import asyncio
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from loguru import logger
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy import inspect, create_engine, text
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import hashlib

from NeurSQL.config.settings import Settings


@dataclass
class TableSchema:
    table_name: str
    columns: List[Dict]
    schema_text: str
    description: Optional[str] = None
    schema_hash: str = ""


@dataclass 
class DatabaseSchemaState:
    db_url: str
    db_hash: str
    tables: Dict[str, TableSchema] = field(default_factory=dict)
    last_updated: str = ""
    
    def to_dict(self) -> dict:
        return {
            "db_url": self.db_url,
            "db_hash": self.db_hash,
            "tables": {
                name: {
                    "table_name": ts.table_name,
                    "schema_hash": ts.schema_hash,
                    "description": ts.description
                }
                for name, ts in self.tables.items()
            },
            "last_updated": self.last_updated
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "DatabaseSchemaState":
        state = cls(
            db_url=data.get("db_url", ""),
            db_hash=data.get("db_hash", ""),
            last_updated=data.get("last_updated", "")
        )
        for name, tdata in data.get("tables", {}).items():
            state.tables[name] = TableSchema(
                table_name=tdata.get("table_name", name),
                columns=[],
                schema_text="",
                description=tdata.get("description"),
                schema_hash=tdata.get("schema_hash", "")
            )
        return state


SCHEMA_DESCRIPTION_PROMPT = """你是一个数据库专家。请分析以下数据表的结构，生成一段简洁的中文描述。

表名：{table_name}

表结构：
{schema_text}

请从以下角度描述这个表：
1. 这个表存储什么数据（业务含义）
2. 主要字段的作用
3. 可能的查询场景（用户可能会问什么问题）

请用简洁的中文回答，控制在200字以内。"""


class SchemaParser:
    def __init__(self, settings: Settings, state_file: Optional[str] = None, max_workers: int = 10):
        self.settings = settings
        self._llm: Optional[ChatOpenAI] = None
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
        self._state_file = state_file
        self._db_states: Dict[str, DatabaseSchemaState] = {}
        self._max_concurrent = max_workers
        
        if state_file:
            self._load_state()
    
    def _load_state(self):
        import pathlib
        state_path = pathlib.Path(self._state_file)
        if state_path.exists():
            try:
                with open(state_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for db_hash, db_data in data.items():
                        self._db_states[db_hash] = DatabaseSchemaState.from_dict(db_data)
                logger.info(f"加载了 {len(self._db_states)} 个数据库的状态")
            except Exception as e:
                logger.warning(f"加载状态文件失败: {e}")
    
    def _save_state(self):
        if not self._state_file:
            return
        import pathlib
        state_path = pathlib.Path(self._state_file)
        state_path.parent.mkdir(parents=True, exist_ok=True)
        
        data = {
            db_hash: state.to_dict()
            for db_hash, state in self._db_states.items()
        }
        
        with open(state_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    @property
    def llm(self) -> ChatOpenAI:
        if self._llm is None:
            if not self.settings.openai_api_key:
                raise ValueError(
                    "API 密钥未配置。请在前端配置页面设置 LLM API Key，"
                    "或编辑 ~/.NeurSQL/config.yaml 文件添加 openai_api_key。"
                )
            self._llm = ChatOpenAI(
                model=self.settings.llm_model,
                openai_api_key=self.settings.openai_api_key,
                openai_api_base=self.settings.openai_api_base,
                temperature=0.3
            )
        return self._llm
    
    def _compute_db_hash(self, db_url: str) -> str:
        return hashlib.md5(db_url.encode()).hexdigest()[:16]
    
    def _compute_schema_hash(self, columns: List[Dict]) -> str:
        col_str = "|".join([
            f"{c['name']}:{c['type']}"
            for c in sorted(columns, key=lambda x: x['name'])
        ])
        return hashlib.md5(col_str.encode()).hexdigest()[:16]
    
    def _compute_tables_hash(self, engine) -> str:
        inspector = inspect(engine)
        tables = sorted(inspector.get_table_names())
        return hashlib.md5("|".join(tables).encode()).hexdigest()[:16]
    
    def _get_single_table_schema(self, engine, table_name: str) -> TableSchema:
        inspector = inspect(engine)
        columns = inspector.get_columns(table_name)
        schema_text = self._format_schema(table_name, columns)
        schema_hash = self._compute_schema_hash(columns)
        
        return TableSchema(
            table_name=table_name,
            columns=columns,
            schema_text=schema_text,
            schema_hash=schema_hash
        )
    
    async def get_table_schemas_async(self, db_url: str) -> List[TableSchema]:
        loop = asyncio.get_event_loop()
        engine = await loop.run_in_executor(self._executor, create_engine, db_url)
        
        try:
            inspector = await loop.run_in_executor(self._executor, inspect, engine)
            tables = await loop.run_in_executor(self._executor, inspector.get_table_names)
            
            semaphore = asyncio.Semaphore(self._max_concurrent)
            
            async def get_single_with_semaphore(table_name: str) -> TableSchema:
                async with semaphore:
                    return await loop.run_in_executor(
                        self._executor,
                        self._get_single_table_schema,
                        engine,
                        table_name
                    )
            
            tasks = [get_single_with_semaphore(table_name) for table_name in tables]
            table_schemas = await asyncio.gather(*tasks)
            
            logger.info(f"[SchemaParser] 并行获取了 {len(table_schemas)} 个表的 Schema")
            return list(table_schemas)
        finally:
            await loop.run_in_executor(self._executor, engine.dispose)
    
    def get_table_schemas(self, db_url: str) -> List[TableSchema]:
        engine = create_engine(db_url)
        inspector = inspect(engine)
        tables = inspector.get_table_names()
        
        table_schemas = []
        for table_name in tables:
            columns = inspector.get_columns(table_name)
            schema_text = self._format_schema(table_name, columns)
            schema_hash = self._compute_schema_hash(columns)
            
            table_schemas.append(TableSchema(
                table_name=table_name,
                columns=columns,
                schema_text=schema_text,
                schema_hash=schema_hash
            ))
        
        return table_schemas
    
    def _format_schema(self, table_name: str, columns: List[Dict]) -> str:
        lines = [f"表名: {table_name}", "字段:"]
        for col in columns:
            nullable = "可空" if col.get('nullable', True) else "非空"
            primary = "主键" if col.get('primary_key', False) else ""
            default = f"默认值: {col.get('default')}" if col.get('default') else ""
            lines.append(
                f"  - {col['name']}: {col['type']} ({nullable}) {primary} {default}".strip()
            )
        return "\n".join(lines)
    
    async def generate_description(self, table_schema: TableSchema) -> str:
        prompt = SCHEMA_DESCRIPTION_PROMPT.format(
            table_name=table_schema.table_name,
            schema_text=table_schema.schema_text
        )
        
        try:
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                self._executor,
                lambda: self.llm.invoke([
                    SystemMessage(content="你是一个数据库专家，擅长分析表结构并生成业务描述。"),
                    HumanMessage(content=prompt)
                ])
            )
            description = response.content.strip()
            logger.info(f"[{table_schema.table_name}] 描述生成成功")
            return description
        except Exception as e:
            logger.error(f"[{table_schema.table_name}] 描述生成失败: {e}")
            return f"表 {table_schema.table_name} 的业务描述生成失败"
    
    def detect_changes(self, db_url: str) -> Dict[str, List[str]]:
        db_hash = self._compute_db_hash(db_url)
        engine = create_engine(db_url)
        current_tables_hash = self._compute_tables_hash(engine)
        
        changes = {
            "new_tables": [],
            "modified_tables": [],
            "deleted_tables": [],
            "unchanged_tables": []
        }
        
        old_state = self._db_states.get(db_hash)
        current_tables = set(inspect(engine).get_table_names())
        
        if old_state is None:
            changes["new_tables"] = list(current_tables)
            return changes
        
        old_tables = set(old_state.tables.keys())
        
        changes["new_tables"] = list(current_tables - old_tables)
        changes["deleted_tables"] = list(old_tables - current_tables)
        
        for table_name in current_tables & old_tables:
            old_hash = old_state.tables[table_name].schema_hash
            columns = inspect(engine).get_columns(table_name)
            new_hash = self._compute_schema_hash(columns)
            
            if old_hash != new_hash:
                changes["modified_tables"].append(table_name)
            else:
                changes["unchanged_tables"].append(table_name)
        
        return changes
    
    async def parse_all_tables(self, db_url: str, force: bool = False) -> List[TableSchema]:
        db_hash = self._compute_db_hash(db_url)
        
        changes = self.detect_changes(db_url)
        
        old_state = self._db_states.get(db_hash)
        
        if not force and not changes["new_tables"] and not changes["modified_tables"] and old_state:
            logger.info("数据库无变更，跳过描述生成")
            # 仍然需要获取 schema_text，因为状态中未存储
            table_schemas = await self.get_table_schemas_async(db_url)
            for ts in table_schemas:
                if ts.table_name in old_state.tables:
                    ts.description = old_state.tables[ts.table_name].description
            return table_schemas
        
        logger.info(f"检测到变更: 新增 {len(changes['new_tables'])} 个, "
                   f"修改 {len(changes['modified_tables'])} 个, "
                   f"删除 {len(changes['deleted_tables'])} 个")
        
        table_schemas = await self.get_table_schemas_async(db_url)
        
        tables_to_process = set(changes["new_tables"]) | set(changes["modified_tables"])
        
        if force:
            tables_to_process = {ts.table_name for ts in table_schemas}
        
        semaphore = asyncio.Semaphore(min(self._max_concurrent, 5))
        
        async def process_table(ts: TableSchema) -> Tuple[str, str]:
            if ts.table_name in tables_to_process:
                async with semaphore:
                    desc = await self.generate_description(ts)
                    return ts.table_name, desc
            else:
                old_state = self._db_states.get(db_hash)
                if old_state and ts.table_name in old_state.tables:
                    return ts.table_name, old_state.tables[ts.table_name].description
                return ts.table_name, ""
        
        results = await asyncio.gather(*[process_table(ts) for ts in table_schemas])
        
        desc_map = {name: desc for name, desc in results}
        for ts in table_schemas:
            ts.description = desc_map.get(ts.table_name, "")
        
        new_state = DatabaseSchemaState(
            db_url=db_url,
            db_hash=db_hash,
            tables={ts.table_name: ts for ts in table_schemas},
            last_updated=datetime.now().isoformat()
        )
        self._db_states[db_hash] = new_state
        self._save_state()
        
        logger.info(f"解析完成，共 {len(table_schemas)} 个表")
        return table_schemas
    
    async def parse_and_stream(
        self, 
        db_url: str, 
        force: bool = False,
        on_table_parsed: Optional[callable] = None
    ) -> List[TableSchema]:
        db_hash = self._compute_db_hash(db_url)
        
        changes = self.detect_changes(db_url)
        old_state = self._db_states.get(db_hash)
        
        if not force and not changes["new_tables"] and not changes["modified_tables"] and old_state:
            logger.info("数据库无变更，跳过解析")
            table_schemas = [
                TableSchema(
                    table_name=name,
                    columns=[],
                    schema_text="",
                    description=ts.description,
                    schema_hash=ts.schema_hash
                )
                for name, ts in old_state.tables.items()
            ]
            if on_table_parsed:
                for ts in table_schemas:
                    await on_table_parsed(ts)
            return table_schemas
        
        logger.info(f"检测到变更: 新增 {len(changes['new_tables'])} 个, "
                   f"修改 {len(changes['modified_tables'])} 个")
        
        table_schemas = await self.get_table_schemas_async(db_url)
        
        tables_to_process = set(changes["new_tables"]) | set(changes["modified_tables"])
        if force:
            tables_to_process = {ts.table_name for ts in table_schemas}
        
        semaphore = asyncio.Semaphore(min(self._max_concurrent, 5))
        
        async def process_single(ts: TableSchema):
            if ts.table_name in tables_to_process:
                async with semaphore:
                    ts.description = await self.generate_description(ts)
            else:
                old_state = self._db_states.get(db_hash)
                if old_state and ts.table_name in old_state.tables:
                    ts.description = old_state.tables[ts.table_name].description
            
            if on_table_parsed:
                await on_table_parsed(ts)
            
            return ts
        
        table_schemas = await asyncio.gather(*[process_single(ts) for ts in table_schemas])
        
        new_state = DatabaseSchemaState(
            db_url=db_url,
            db_hash=db_hash,
            tables={ts.table_name: ts for ts in table_schemas},
            last_updated=datetime.now().isoformat()
        )
        self._db_states[db_hash] = new_state
        self._save_state()
        
        logger.info(f"流式解析完成，共 {len(table_schemas)} 个表")
        return table_schemas
    
    def format_for_rag(self, table_schema: TableSchema, db_name: str = "default") -> str:
        return f"""## 数据库: {db_name} | 表: {table_schema.table_name}

### 表结构
{table_schema.schema_text}

### 业务描述
{table_schema.description}

### 可能的查询
用户可能会查询这个表来获取关于 {table_schema.table_name} 相关的信息。
"""
