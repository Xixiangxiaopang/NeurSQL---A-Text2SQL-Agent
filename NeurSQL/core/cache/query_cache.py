import hashlib
from typing import Optional, Callable, Any, Awaitable
from datetime import timedelta
from loguru import logger

from NeurSQL.config.settings import Settings
from NeurSQL.core.cache.models import CacheEntry
from NeurSQL.core.cache.cache_storage import CacheStorage


class QueryCache:
    def __init__(self, settings: Settings, ttl_seconds: int = 86400):
        self.settings = settings
        self.ttl_seconds = ttl_seconds
        self.storage = CacheStorage()
        self._hits = 0
        self._misses = 0
    
    def _compute_key(self, question: str, schema_hash: str = "") -> str:
        normalized = question.strip().lower()
        content = f"{normalized}:{schema_hash}"
        return hashlib.md5(content.encode()).hexdigest()
    
    def _compute_schema_hash(self, db_url: str) -> str:
        return hashlib.md5(db_url.encode()).hexdigest()[:16]
    
    async def get_or_generate(
        self,
        question: str,
        db_url: str,
        generator: Callable[[], Awaitable[Any]]
    ) -> Any:
        schema_hash = self._compute_schema_hash(db_url)
        key = self._compute_key(question, schema_hash)
        
        entry = self.storage.get(key)
        if entry and entry.is_valid():
            self._hits += 1
            logger.info(f"[QueryCache] 缓存命中: {key[:8]}...")
            return entry.sql
        
        self._misses += 1
        logger.info(f"[QueryCache] 缓存未命中，生成新结果: {key[:8]}...")
        
        result = await generator()
        
        if isinstance(result, str):
            sql = result
        else:
            sql = result.sql if hasattr(result, 'sql') else str(result)
        
        new_entry = CacheEntry(
            key=key,
            question=question,
            sql=sql,
            schema_hash=schema_hash,
            ttl_seconds=self.ttl_seconds
        )
        self.storage.set(new_entry)
        
        return result
    
    def get(self, question: str, db_url: str) -> Optional[str]:
        schema_hash = self._compute_schema_hash(db_url)
        key = self._compute_key(question, schema_hash)
        entry = self.storage.get(key)
        if entry and entry.is_valid():
            self._hits += 1
            return entry.sql
        return None
    
    def set(self, question: str, db_url: str, sql: str):
        schema_hash = self._compute_schema_hash(db_url)
        key = self._compute_key(question, schema_hash)
        entry = CacheEntry(
            key=key,
            question=question,
            sql=sql,
            schema_hash=schema_hash,
            ttl_seconds=self.ttl_seconds
        )
        self.storage.set(entry)
    
    def invalidate(self, question: str, db_url: str):
        schema_hash = self._compute_schema_hash(db_url)
        key = self._compute_key(question, schema_hash)
        self.storage.delete(key)
    
    def clear_all(self):
        self.storage.clear()
        self._hits = 0
        self._misses = 0
    
    def get_stats(self) -> dict:
        storage_stats = self.storage.get_stats()
        total = self._hits + self._misses
        return {
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": self._hits / total if total > 0 else 0,
            "total_entries": storage_stats.total_entries,
            "oldest_entry": storage_stats.oldest_entry.isoformat() if storage_stats.oldest_entry else None,
            "newest_entry": storage_stats.newest_entry.isoformat() if storage_stats.newest_entry else None
        }
    
    def cleanup(self) -> int:
        return self.storage.cleanup_expired()
