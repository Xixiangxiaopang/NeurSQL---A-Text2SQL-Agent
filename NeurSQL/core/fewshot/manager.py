from typing import List, Optional
import numpy as np
from loguru import logger

from NeurSQL.config.settings import Settings
from NeurSQL.core.fewshot.models import Example
from NeurSQL.core.fewshot.example_store import ExampleStore


class FewShotManager:
    def __init__(self, settings: Settings, store: ExampleStore = None):
        self.settings = settings
        self.store = store or ExampleStore()
        self._embeddings: dict = {}
    
    async def get_relevant_examples(
        self,
        question: str,
        top_k: int = 3,
        min_similarity: float = 0.5
    ) -> List[Example]:
        examples = self.store.get_all()
        
        if not examples:
            return []
        
        try:
            question_embedding = await self._get_embedding(question)
        except Exception as e:
            logger.warning(f"[FewShotManager] 获取问题嵌入失败: {e}")
            return examples[:top_k]
        
        scored = []
        for example in examples:
            if example.embedding is None:
                try:
                    example.embedding = await self._get_embedding(example.question)
                except Exception:
                    continue
            
            if example.embedding is not None:
                similarity = self._cosine_similarity(question_embedding, example.embedding)
                if similarity >= min_similarity:
                    scored.append((similarity, example))
        
        scored.sort(key=lambda x: x[0], reverse=True)
        return [ex for _, ex in scored[:top_k]]
    
    def format_examples(self, examples: List[Example]) -> str:
        if not examples:
            return ""
        
        lines = ["参考示例："]
        for i, ex in enumerate(examples, 1):
            lines.append(f"\n示例 {i}:")
            lines.append(f"问题: {ex.question}")
            lines.append(f"SQL: {ex.sql}")
        
        return "\n".join(lines)
    
    def add_example(
        self,
        question: str,
        sql: str,
        tables: List[str] = None,
        tags: List[str] = None,
        difficulty: str = "medium"
    ) -> str:
        example = Example(
            id="",
            question=question,
            sql=sql,
            tables=tables or [],
            tags=tags or [],
            difficulty=difficulty
        )
        return self.store.add(example)
    
    def remove_example(self, example_id: str):
        self.store.remove(example_id)
    
    def get_all_examples(self) -> List[Example]:
        return self.store.get_all()
    
    def get_examples_by_tags(self, tags: List[str]) -> List[Example]:
        return self.store.get_by_tags(tags)
    
    def get_examples_by_tables(self, tables: List[str]) -> List[Example]:
        return self.store.get_by_tables(tables)
    
    async def _get_embedding(self, text: str) -> np.ndarray:
        if text in self._embeddings:
            return self._embeddings[text]
        
        from langchain_openai import OpenAIEmbeddings
        
        embeddings = OpenAIEmbeddings(
            model=self.settings.embedding_model,
            openai_api_key=self.settings.embedding_api_key or self.settings.openai_api_key,
            openai_api_base=self.settings.embedding_api_base
        )
        
        result = await embeddings.aembed_query(text)
        embedding = np.array(result)
        self._embeddings[text] = embedding
        return embedding
    
    def _cosine_similarity(self, a: np.ndarray, b: np.ndarray) -> float:
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return float(np.dot(a, b) / (norm_a * norm_b))
    
    def clear_embedding_cache(self):
        self._embeddings.clear()
