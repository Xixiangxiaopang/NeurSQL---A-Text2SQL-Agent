import json
from pathlib import Path
from typing import Optional, Dict
from datetime import datetime
from loguru import logger

from NeurSQL.core.cache.models import CacheEntry, CacheStats


class CacheStorage:
    def __init__(self, cache_dir: Path = None):
        self.cache_dir = cache_dir or Path.home() / ".NeurSQL" / "cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.index_file = self.cache_dir / "index.json"
        self._index: Dict[str, str] = self._load_index()
    
    def _load_index(self) -> Dict[str, str]:
        if self.index_file.exists():
            try:
                return json.loads(self.index_file.read_text(encoding='utf-8'))
            except Exception:
                return {}
        return {}
    
    def _save_index(self):
        self.index_file.write_text(
            json.dumps(self._index, indent=2, ensure_ascii=False),
            encoding='utf-8'
        )
    
    def get(self, key: str) -> Optional[CacheEntry]:
        if key not in self._index:
            return None
        
        cache_file = self.cache_dir / self._index[key]
        if not cache_file.exists():
            del self._index[key]
            self._save_index()
            return None
        
        try:
            data = json.loads(cache_file.read_text(encoding='utf-8'))
            data['created_at'] = datetime.fromisoformat(data['created_at']) if data.get('created_at') else None
            data['expires_at'] = datetime.fromisoformat(data['expires_at']) if data.get('expires_at') else None
            entry = CacheEntry(**data)
            
            if entry.is_expired():
                self.delete(key)
                return None
            
            entry.hit_count += 1
            self._save_entry(entry)
            
            return entry
        except Exception as e:
            logger.warning(f"[CacheStorage] 读取缓存失败: {e}")
            return None
    
    def set(self, entry: CacheEntry):
        cache_file = self.cache_dir / f"{entry.key}.json"
        self._index[entry.key] = f"{entry.key}.json"
        self._save_index()
        self._save_entry(entry)
    
    def delete(self, key: str):
        if key in self._index:
            cache_file = self.cache_dir / self._index[key]
            if cache_file.exists():
                cache_file.unlink()
            del self._index[key]
            self._save_index()
    
    def clear(self):
        for key in list(self._index.keys()):
            self.delete(key)
    
    def _save_entry(self, entry: CacheEntry):
        cache_file = self.cache_dir / f"{entry.key}.json"
        data = entry.to_dict()
        cache_file.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding='utf-8'
        )
    
    def get_stats(self) -> CacheStats:
        entries = []
        for key in list(self._index.keys()):
            entry = self.get(key)
            if entry:
                entries.append(entry)
        
        total_hits = sum(e.hit_count for e in entries)
        
        return CacheStats(
            total_entries=len(entries),
            total_hits=total_hits,
            total_misses=0,
            hit_rate=0.0,
            oldest_entry=min(e.created_at for e in entries) if entries else None,
            newest_entry=max(e.created_at for e in entries) if entries else None
        )
    
    def cleanup_expired(self) -> int:
        cleaned = 0
        for key in list(self._index.keys()):
            entry = self.get(key)
            if entry and entry.is_expired():
                self.delete(key)
                cleaned += 1
        return cleaned
