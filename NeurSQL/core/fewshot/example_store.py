import json
from pathlib import Path
from typing import List, Optional
import uuid
from loguru import logger

from NeurSQL.core.fewshot.models import Example


DEFAULT_EXAMPLES = [
    {
        "id": "ex001",
        "question": "查询所有用户",
        "sql": "SELECT * FROM users",
        "tables": ["users"],
        "tags": ["basic", "select"],
        "difficulty": "easy"
    },
    {
        "id": "ex002",
        "question": "查询最近10条订单",
        "sql": "SELECT * FROM orders ORDER BY created_at DESC LIMIT 10",
        "tables": ["orders"],
        "tags": ["limit", "order"],
        "difficulty": "easy"
    },
    {
        "id": "ex003",
        "question": "统计每个用户的订单数量",
        "sql": "SELECT user_id, COUNT(*) as order_count FROM orders GROUP BY user_id",
        "tables": ["orders"],
        "tags": ["aggregate", "group_by"],
        "difficulty": "medium"
    },
    {
        "id": "ex004",
        "question": "查询订单金额大于平均值的订单",
        "sql": "SELECT * FROM orders WHERE amount > (SELECT AVG(amount) FROM orders)",
        "tables": ["orders"],
        "tags": ["subquery", "aggregate"],
        "difficulty": "hard"
    },
    {
        "id": "ex005",
        "question": "查询用户及其订单信息",
        "sql": "SELECT u.*, o.* FROM users u LEFT JOIN orders o ON u.id = o.user_id",
        "tables": ["users", "orders"],
        "tags": ["join"],
        "difficulty": "medium"
    }
]


class ExampleStore:
    def __init__(self, store_path: Path = None):
        self.store_path = store_path or Path.home() / ".NeurSQL" / "fewshot" / "examples.json"
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self._examples: List[Example] = self._load()
    
    def _load(self) -> List[Example]:
        if self.store_path.exists():
            try:
                data = json.loads(self.store_path.read_text(encoding='utf-8'))
                return [Example(**item) for item in data]
            except Exception as e:
                logger.warning(f"[ExampleStore] 加载示例失败: {e}")
        
        examples = [Example(**item) for item in DEFAULT_EXAMPLES]
        self._save(examples)
        return examples
    
    def _save(self, examples: List[Example] = None):
        examples = examples or self._examples
        data = [e.to_dict() for e in examples]
        self.store_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding='utf-8'
        )
    
    def add(self, example: Example) -> str:
        if not example.id:
            example.id = f"ex_{uuid.uuid4().hex[:8]}"
        self._examples.append(example)
        self._save()
        return example.id
    
    def remove(self, example_id: str):
        self._examples = [e for e in self._examples if e.id != example_id]
        self._save()
    
    def get_all(self) -> List[Example]:
        return self._examples
    
    def get_by_id(self, example_id: str) -> Optional[Example]:
        for e in self._examples:
            if e.id == example_id:
                return e
        return None
    
    def get_by_tags(self, tags: List[str]) -> List[Example]:
        return [
            e for e in self._examples
            if any(tag in e.tags for tag in tags)
        ]
    
    def get_by_tables(self, tables: List[str]) -> List[Example]:
        return [
            e for e in self._examples
            if any(table in e.tables for table in tables)
        ]
    
    def get_by_difficulty(self, difficulty: str) -> List[Example]:
        return [e for e in self._examples if e.difficulty == difficulty]
    
    def update(self, example_id: str, **kwargs) -> Optional[Example]:
        for i, e in enumerate(self._examples):
            if e.id == example_id:
                for key, value in kwargs.items():
                    if hasattr(e, key):
                        setattr(e, key, value)
                self._save()
                return e
        return None
    
    def count(self) -> int:
        return len(self._examples)
