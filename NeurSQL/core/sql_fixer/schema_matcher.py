from typing import List, Optional
from dataclasses import dataclass
import re
from loguru import logger


@dataclass
class MatchResult:
    original: str
    matched: str
    similarity: float
    match_type: str


class SchemaMatcher:
    """
    Schema 匹配器
    
    职责：
    1. 根据错误信息查找相似的字段名
    2. 根据错误信息查找相似的表名
    3. 计算字符串相似度
    """
    
    def __init__(self, schema_context: str):
        self.schema_context = schema_context
        self._tables: List[str] = []
        self._columns: dict = {}
        self._parse_schema()
    
    def _parse_schema(self):
        table_pattern = r'(?:CREATE TABLE|Table)[:\s]+[`"\[]?(\w+)[`"\]]?'
        self._tables = list(set(re.findall(table_pattern, self.schema_context, re.IGNORECASE)))
        
        column_pattern = r'[`"\[]?(\w+)[`"\]]?\s+(?:VARCHAR|INT|INTEGER|TEXT|BOOLEAN|DATE|DATETIME|TIMESTAMP|FLOAT|DOUBLE|DECIMAL|BIGINT|SMALLINT)'
        columns = list(set(re.findall(column_pattern, self.schema_context, re.IGNORECASE)))
        
        for col in columns:
            col_lower = col.lower()
            if col_lower not in ['create', 'table', 'index', 'primary', 'key', 'foreign', 'references', 'not', 'null', 'default']:
                self._columns[col] = col
        
        logger.debug(f"[SchemaMatcher] 解析了 {len(self._tables)} 个表, {len(self._columns)} 个字段")
    
    def find_similar_column(self, column_name: str, table_name: Optional[str] = None) -> List[MatchResult]:
        results = []
        column_lower = column_name.lower()
        
        for col in self._columns.keys():
            similarity = self._calculate_similarity(column_name, col)
            if similarity >= 0.3:
                results.append(MatchResult(
                    original=column_name,
                    matched=col,
                    similarity=similarity,
                    match_type="column"
                ))
        
        results.sort(key=lambda x: x.similarity, reverse=True)
        return results[:5]
    
    def find_similar_table(self, table_name: str) -> List[MatchResult]:
        results = []
        
        for table in self._tables:
            similarity = self._calculate_similarity(table_name, table)
            if similarity >= 0.3:
                results.append(MatchResult(
                    original=table_name,
                    matched=table,
                    similarity=similarity,
                    match_type="table"
                ))
        
        results.sort(key=lambda x: x.similarity, reverse=True)
        return results[:5]
    
    def _calculate_similarity(self, s1: str, s2: str) -> float:
        s1_lower = s1.lower()
        s2_lower = s2.lower()
        
        if s1_lower == s2_lower:
            return 1.0
        
        if s1_lower in s2_lower or s2_lower in s1_lower:
            return 0.8
        
        edit_distance = self._levenshtein_distance(s1_lower, s2_lower)
        max_len = max(len(s1_lower), len(s2_lower))
        if max_len == 0:
            return 1.0
        
        similarity = 1.0 - (edit_distance / max_len)
        
        if self._is_camel_case(s1) or self._is_camel_case(s2):
            words1 = self._split_camel_case(s1_lower)
            words2 = self._split_camel_case(s2_lower)
            word_similarity = self._word_set_similarity(words1, words2)
            similarity = max(similarity, word_similarity)
        
        if self._is_snake_case(s1) or self._is_snake_case(s2):
            words1 = s1_lower.split('_')
            words2 = s2_lower.split('_')
            word_similarity = self._word_set_similarity(words1, words2)
            similarity = max(similarity, word_similarity)
        
        return similarity
    
    def _levenshtein_distance(self, s1: str, s2: str) -> int:
        if len(s1) < len(s2):
            return self._levenshtein_distance(s2, s1)
        
        if len(s2) == 0:
            return len(s1)
        
        previous_row = range(len(s2) + 1)
        for i, c1 in enumerate(s1):
            current_row = [i + 1]
            for j, c2 in enumerate(s2):
                insertions = previous_row[j + 1] + 1
                deletions = current_row[j] + 1
                substitutions = previous_row[j] + (c1 != c2)
                current_row.append(min(insertions, deletions, substitutions))
            previous_row = current_row
        
        return previous_row[-1]
    
    def _is_camel_case(self, s: str) -> bool:
        return bool(re.match(r'^[a-z]+[A-Z]', s))
    
    def _is_snake_case(self, s: str) -> bool:
        return '_' in s and s.lower() == s
    
    def _split_camel_case(self, s: str) -> List[str]:
        return re.findall(r'[a-z]+', s)
    
    def _word_set_similarity(self, words1: List[str], words2: List[str]) -> float:
        if not words1 or not words2:
            return 0.0
        
        set1 = set(words1)
        set2 = set(words2)
        
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        
        return intersection / union if union > 0 else 0.0
    
    def get_all_tables(self) -> List[str]:
        return self._tables.copy()
    
    def get_all_columns(self) -> List[str]:
        return list(self._columns.keys())
