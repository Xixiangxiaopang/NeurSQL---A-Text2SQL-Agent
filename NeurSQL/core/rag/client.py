import os
import asyncio
import numpy as np
import json
from pathlib import Path
from typing import Optional, List, Dict, Set
from lightrag import LightRAG, QueryParam
from lightrag.utils import wrap_embedding_func_with_attrs
from lightrag.llm.openai import openai_complete_if_cache, openai_embed
from NeurSQL.config.settings import Settings
from NeurSQL.core.rag.schema_parser import TableSchema
from loguru import logger
import hashlib


class LightRAGClient:
    def __init__(self, working_dir: Path, settings: Settings):
        self.working_dir = working_dir
        self.settings = settings
        self._rag_instances: Dict[str, LightRAG] = {}
        self._indexed_tables: Dict[str, Set[str]] = {}
        self._table_hashes: Dict[str, Dict[str, str]] = {}
        self._current_db: Optional[str] = None
        self._index_state_file = working_dir / "index_state.json"
        self._load_index_state()

    async def _create_llm_func(
        self, prompt, system_prompt=None, history_messages=[], keyword_extraction=False, **kwargs
    ) -> str:
        return await openai_complete_if_cache(
            self.settings.llm_model,
            prompt,
            system_prompt=system_prompt,
            history_messages=history_messages,
            api_key=self.settings.openai_api_key,
            base_url=self.settings.openai_api_base,
            **kwargs
        )

    def _create_embedding_func(self):
        settings = self.settings
        embedding_api_key = settings.embedding_api_key or settings.openai_api_key
        embedding_api_base = settings.embedding_api_base or settings.openai_api_base
        
        @wrap_embedding_func_with_attrs(
            embedding_dim=settings.embedding_dim,
            max_token_size=8192,
            model_name=settings.embedding_model
        )
        async def embedding_func(texts: list[str]) -> np.ndarray:
            return await openai_embed.func(
                texts,
                model=settings.embedding_model,
                api_key=embedding_api_key,
                base_url=embedding_api_base
            )
        
        return embedding_func

    def _load_index_state(self):
        if self._index_state_file.exists():
            try:
                with open(self._index_state_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self._indexed_tables = {
                        k: set(v) for k, v in data.get("indexed_tables", {}).items()
                    }
                    self._table_hashes = data.get("table_hashes", {})
                logger.info(f"加载了 {len(self._indexed_tables)} 个数据库的索引状态")
            except Exception as e:
                logger.warning(f"加载索引状态失败: {e}")
    
    def _save_index_state(self):
        try:
            self._index_state_file.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "indexed_tables": {
                    k: list(v) for k, v in self._indexed_tables.items()
                },
                "table_hashes": self._table_hashes
            }
            with open(self._index_state_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning(f"保存索引状态失败: {e}")

    def _get_db_hash(self, db_url: str) -> str:
        return hashlib.md5(db_url.encode()).hexdigest()[:16]

    def _get_db_working_dir(self, db_url: str) -> Path:
        db_hash = self._get_db_hash(db_url)
        return self.working_dir / db_hash

    async def initialize_db(self, db_url: str):
        db_hash = self._get_db_hash(db_url)
        
        if db_hash in self._rag_instances:
            logger.info(f"数据库 {db_hash} 已初始化")
            return
        
        db_working_dir = self._get_db_working_dir(db_url)
        if not db_working_dir.exists():
            db_working_dir.mkdir(parents=True, exist_ok=True)
        
        embedding_func = self._create_embedding_func()
        
        rag = LightRAG(
            working_dir=str(db_working_dir),
            llm_model_func=self._create_llm_func,
            embedding_func=embedding_func
        )
        
        await rag.initialize_storages()
        
        self._rag_instances[db_hash] = rag
        if db_hash not in self._indexed_tables:
            self._indexed_tables[db_hash] = set()
        if db_hash not in self._table_hashes:
            self._table_hashes[db_hash] = {}
        logger.info(f"数据库 {db_hash} LightRAG 初始化完成")

    def set_current_db(self, db_url: str):
        self._current_db = self._get_db_hash(db_url)
        logger.info(f"切换到数据库 {self._current_db}")

    def get_rag(self, db_url: Optional[str] = None) -> LightRAG:
        db_hash = self._get_db_hash(db_url) if db_url else self._current_db
        
        if db_hash is None:
            raise RuntimeError("未设置当前数据库")
        
        if db_hash not in self._rag_instances:
            raise RuntimeError(f"数据库 {db_hash} 未初始化，请先调用 initialize_db()")
        
        return self._rag_instances[db_hash]

    def _compute_table_content_hash(self, table_schema: TableSchema, db_name: str = "default") -> str:
        content = self._format_for_rag(table_schema, db_name)
        return hashlib.md5(content.encode()).hexdigest()[:16]

    async def index_table_schema(self, table_schema: TableSchema, db_url: str, db_name: str = "default"):
        db_hash = self._get_db_hash(db_url)
        
        if db_hash not in self._rag_instances:
            await self.initialize_db(db_url)
        
        old_hash = self._table_hashes.get(db_hash, {}).get(table_schema.table_name)
        new_hash = table_schema.schema_hash
        
        if old_hash == new_hash and table_schema.table_name in self._indexed_tables.get(db_hash, set()):
            logger.info(f"数据库 {db_hash} 表 {table_schema.table_name} 无变更，跳过索引")
            return
        
        rag = self._rag_instances[db_hash]
        content = self._format_for_rag(table_schema, db_name)
        
        await rag.ainsert(content)
        self._indexed_tables[db_hash].add(table_schema.table_name)
        if db_hash not in self._table_hashes:
            self._table_hashes[db_hash] = {}
        self._table_hashes[db_hash][table_schema.table_name] = new_hash
        self._save_index_state()
        logger.info(f"数据库 {db_hash} 表 {table_schema.table_name} 已索引")

    async def index_all_tables(self, table_schemas: List[TableSchema], db_url: str, db_name: str = "default", max_concurrent: int = 5):
        db_hash = self._get_db_hash(db_url)
        
        if db_hash not in self._rag_instances:
            await self.initialize_db(db_url)
        
        tables_to_index = []
        tables_skipped = []
        
        for ts in table_schemas:
            old_hash = self._table_hashes.get(db_hash, {}).get(ts.table_name)
            new_hash = ts.schema_hash
            
            if old_hash == new_hash and ts.table_name in self._indexed_tables.get(db_hash, set()):
                tables_skipped.append(ts.table_name)
            else:
                tables_to_index.append(ts)
        
        if tables_skipped:
            logger.info(f"数据库 {db_hash} 跳过 {len(tables_skipped)} 个无变更的表: {', '.join(tables_skipped[:5])}{'...' if len(tables_skipped) > 5 else ''}")
        
        if not tables_to_index:
            logger.info(f"数据库 {db_hash} 所有表均无变更，跳过索引")
            return
        
        logger.info(f"开始并行索引数据库 {db_hash} 的 {len(tables_to_index)} 个表 (并发数: {max_concurrent})...")
        
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def index_with_semaphore(ts: TableSchema):
            async with semaphore:
                await self.index_table_schema(ts, db_url, db_name)
        
        tasks = [index_with_semaphore(ts) for ts in tables_to_index]
        await asyncio.gather(*tasks)
        
        logger.info(f"数据库 {db_hash} 索引完成 (新索引: {len(tables_to_index)}, 跳过: {len(tables_skipped)})")
    
    async def index_table_streaming(
        self,
        table_schemas: List[TableSchema],
        db_url: str,
        db_name: str = "default",
        max_concurrent: int = 5,
        on_indexed: Optional[callable] = None
    ):
        db_hash = self._get_db_hash(db_url)
        
        if db_hash not in self._rag_instances:
            await self.initialize_db(db_url)
        
        tables_to_index = []
        tables_skipped = []
        
        for ts in table_schemas:
            old_hash = self._table_hashes.get(db_hash, {}).get(ts.table_name)
            new_hash = ts.schema_hash
            
            if old_hash == new_hash and ts.table_name in self._indexed_tables.get(db_hash, set()):
                tables_skipped.append(ts.table_name)
                if on_indexed:
                    await on_indexed(ts)
            else:
                tables_to_index.append(ts)
        
        if tables_skipped:
            logger.info(f"数据库 {db_hash} 跳过 {len(tables_skipped)} 个无变更的表")
        
        if not tables_to_index:
            logger.info(f"数据库 {db_hash} 所有表均无变更，跳过索引")
            return
        
        logger.info(f"开始流式索引数据库 {db_hash} 的 {len(tables_to_index)} 个表...")
        
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def index_single(ts: TableSchema):
            async with semaphore:
                await self.index_table_schema(ts, db_url, db_name)
                if on_indexed:
                    await on_indexed(ts)
        
        await asyncio.gather(*[index_single(ts) for ts in tables_to_index])
        
        logger.info(f"数据库 {db_hash} 流式索引完成 (新索引: {len(tables_to_index)}, 跳过: {len(tables_skipped)})")

    async def retrieve_relevant_schema(
        self, 
        question: str, 
        db_url: Optional[str] = None, 
        mode: str = "hybrid",
        max_length: int = 4000,
        top_k: int = 20,
        max_entity_tokens: int = 2000,
        max_relation_tokens: int = 2000,
        max_total_tokens: int = 8000
    ) -> str:
        rag = self.get_rag(db_url)
        
        result = await rag.aquery(
            question,
            param=QueryParam(
                mode=mode,
                only_need_context=True,
                top_k=top_k,
                max_entity_tokens=max_entity_tokens,
                max_relation_tokens=max_relation_tokens,
                max_total_tokens=max_total_tokens
            )
        )
        
        if result:
            if len(result) > max_length:
                result = result[:max_length] + "\n... (上下文已截断)"
            logger.info(f"[RAG] 检索到相关 Schema 上下文 (长度: {len(result)})")
        else:
            logger.info("[RAG] 未检索到相关 Schema")
        
        return result

    def is_table_indexed(self, table_name: str, db_url: Optional[str] = None) -> bool:
        db_hash = self._get_db_hash(db_url) if db_url else self._current_db
        if db_hash is None:
            return False
        return table_name in self._indexed_tables.get(db_hash, set())

    def get_indexed_tables(self, db_url: Optional[str] = None) -> set:
        db_hash = self._get_db_hash(db_url) if db_url else self._current_db
        if db_hash is None:
            return set()
        return self._indexed_tables.get(db_hash, set()).copy()

    def get_all_databases(self) -> List[str]:
        return list(self._rag_instances.keys())

    async def remove_db(self, db_url: str):
        db_hash = self._get_db_hash(db_url)
        
        if db_hash in self._rag_instances:
            await self._rag_instances[db_hash].finalize_storages()
            del self._rag_instances[db_hash]
            del self._indexed_tables[db_hash]
            logger.info(f"数据库 {db_hash} 已移除")

    async def finalize(self):
        for rag in self._rag_instances.values():
            await rag.finalize_storages()

    def _format_for_rag(self, table_schema: TableSchema, db_name: str = "default") -> str:
        return f"""## 数据库: {db_name} | 表: {table_schema.table_name}

### 表结构
{table_schema.schema_text}

### 业务描述
{table_schema.description}

### 可能的查询
用户可能会查询这个表来获取关于 {table_schema.table_name} 相关的信息。
"""


def create_lightrag_client(working_dir: Path, settings: Settings) -> LightRAGClient:
    return LightRAGClient(working_dir, settings)
