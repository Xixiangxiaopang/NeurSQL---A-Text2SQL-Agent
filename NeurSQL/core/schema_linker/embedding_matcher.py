from typing import List, Optional, Dict, Tuple
import numpy as np
from dataclasses import dataclass

from NeurSQL.config.settings import Settings
from NeurSQL.core.schema_linker.models import TableInfo, ColumnInfo


@dataclass
class MatchResult:
    name: str
    score: float
    match_type: str


class EmbeddingMatcher:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._table_embeddings: Dict[str, np.ndarray] = {}
        self._column_embeddings: Dict[str, np.ndarray] = {}
        self._embedding_cache: Dict[str, np.ndarray] = {}
    
    async def index_schema(self, tables: List[str], columns: List[str]):
        for table in tables:
            if table not in self._table_embeddings:
                self._table_embeddings[table] = await self._get_embedding(table)
        
        for column in columns:
            if column not in self._column_embeddings:
                self._column_embeddings[column] = await self._get_embedding(column)
    
    async def match_tables(
        self, 
        question_embedding: np.ndarray, 
        top_k: int = 5,
        threshold: float = 0.5
    ) -> List[MatchResult]:
        results = []
        
        for table, embedding in self._table_embeddings.items():
            score = self._cosine_similarity(question_embedding, embedding)
            if score >= threshold:
                results.append(MatchResult(
                    name=table,
                    score=score,
                    match_type="semantic"
                ))
        
        results.sort(key=lambda x: x.score, reverse=True)
        return results[:top_k]
    
    async def match_columns(
        self,
        question_embedding: np.ndarray,
        table_names: List[str],
        top_k: int = 10,
        threshold: float = 0.5
    ) -> List[MatchResult]:
        results = []
        
        for column, embedding in self._column_embeddings.items():
            table_prefix = column.split('.')[0] if '.' in column else ''
            if table_prefix and table_prefix not in table_names:
                continue
            
            score = self._cosine_similarity(question_embedding, embedding)
            if score >= threshold:
                results.append(MatchResult(
                    name=column,
                    score=score,
                    match_type="semantic"
                ))
        
        results.sort(key=lambda x: x.score, reverse=True)
        return results[:top_k]
    
    async def _get_embedding(self, text: str) -> np.ndarray:
        if text in self._embedding_cache:
            return self._embedding_cache[text]
        
        from langchain_openai import OpenAIEmbeddings
        
        embeddings = OpenAIEmbeddings(
            model=self.settings.embedding_model,
            openai_api_key=self.settings.embedding_api_key or self.settings.openai_api_key,
            openai_api_base=self.settings.embedding_api_base
        )
        
        result = await embeddings.aembed_query(text)
        embedding = np.array(result)
        self._embedding_cache[text] = embedding
        return embedding
    
    def _cosine_similarity(self, a: np.ndarray, b: np.ndarray) -> float:
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return float(np.dot(a, b) / (norm_a * norm_b))
    
    def clear_cache(self):
        self._embedding_cache.clear()
