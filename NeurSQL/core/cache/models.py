from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional, Any


@dataclass
class CacheEntry:
    key: str
    question: str
    sql: str
    result: Optional[Any] = None
    schema_hash: str = ""
    created_at: datetime = None
    expires_at: Optional[datetime] = None
    hit_count: int = 0
    ttl_seconds: int = 86400
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.now()
        if self.expires_at is None:
            self.expires_at = datetime.now() + timedelta(seconds=self.ttl_seconds)
    
    def is_expired(self) -> bool:
        return datetime.now() > self.expires_at
    
    def is_valid(self) -> bool:
        return not self.is_expired()
    
    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "question": self.question,
            "sql": self.sql,
            "schema_hash": self.schema_hash,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "hit_count": self.hit_count,
            "ttl_seconds": self.ttl_seconds
        }


@dataclass
class CacheStats:
    total_entries: int
    total_hits: int
    total_misses: int
    hit_rate: float
    oldest_entry: Optional[datetime]
    newest_entry: Optional[datetime]
    
    def to_dict(self) -> dict:
        return {
            "total_entries": self.total_entries,
            "total_hits": self.total_hits,
            "total_misses": self.total_misses,
            "hit_rate": self.hit_rate,
            "oldest_entry": self.oldest_entry.isoformat() if self.oldest_entry else None,
            "newest_entry": self.newest_entry.isoformat() if self.newest_entry else None
        }
