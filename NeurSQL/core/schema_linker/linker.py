from typing import List, Optional
from dataclasses import dataclass
from loguru import logger

from NeurSQL.config.settings import Settings
from NeurSQL.core.database_manager import DatabaseManager
from NeurSQL.core.schema_linker.models import LinkedSchema, TableInfo, ColumnInfo, Relationship
from NeurSQL.core.schema_linker.keyword_extractor import KeywordExtractor, ExtractionConfig
from NeurSQL.core.schema_linker.embedding_matcher import EmbeddingMatcher


@dataclass
class LinkerConfig:
    max_tables: int = 5
    max_columns: int = 20
    table_threshold: float = 0.3
    column_threshold: float = 0.4
    use_embedding: bool = True
    use_keyword: bool = True


class SchemaLinker:
    def __init__(self, settings: Settings, config: LinkerConfig = None):
        self.settings = settings
        self.config = config or LinkerConfig()
        self.keyword_extractor = KeywordExtractor()
        self.embedding_matcher = EmbeddingMatcher(settings) if self.config.use_embedding else None
        self._schema_cache: dict = {}
    
    async def link(self, question: str, db_url: str) -> LinkedSchema:
        schema = await self._get_schema(db_url)
        
        extraction = self.keyword_extractor.extract(question)
        
        tables = await self._find_relevant_tables(question, extraction, schema)
        columns = await self._find_relevant_columns(question, extraction, schema, tables)
        relationships = self._find_relationships(schema, tables)
        
        return LinkedSchema(
            tables=tables,
            columns=columns,
            relationships=relationships,
            total_score=sum(t.relevance_score for t in tables) / len(tables) if tables else 0
        )
    
    async def _get_schema(self, db_url: str) -> dict:
        if db_url not in self._schema_cache:
            db_manager = DatabaseManager()
            self._schema_cache[db_url] = db_manager.get_full_schema(db_url)
        return self._schema_cache[db_url]
    
    async def _find_relevant_tables(
        self, 
        question: str, 
        extraction, 
        schema: dict
    ) -> List[TableInfo]:
        tables = []
        table_names = list(schema.get('tables', {}).keys())
        
        keyword_matches = self._keyword_match_tables(extraction.keywords, table_names)
        
        embedding_matches = []
        if self.embedding_matcher and self.config.use_embedding:
            try:
                await self.embedding_matcher.index_schema(table_names, [])
                question_embedding = await self.embedding_matcher._get_embedding(question)
                embedding_matches = await self.embedding_matcher.match_tables(
                    question_embedding,
                    top_k=self.config.max_tables,
                    threshold=self.config.table_threshold
                )
            except Exception as e:
                logger.warning(f"[SchemaLinker] Embedding 匹配失败: {e}")
        
        all_tables = {}
        for name, score in keyword_matches:
            all_tables[name] = TableInfo(
                name=name,
                relevance_score=score,
                match_type="keyword"
            )
        
        for match in embedding_matches:
            if match.name in all_tables:
                all_tables[match.name].relevance_score = max(
                    all_tables[match.name].relevance_score,
                    match.score
                )
                all_tables[match.name].match_type = "hybrid"
            else:
                all_tables[match.name] = TableInfo(
                    name=match.name,
                    relevance_score=match.score,
                    match_type="semantic"
                )
        
        sorted_tables = sorted(all_tables.values(), key=lambda x: x.relevance_score, reverse=True)
        return sorted_tables[:self.config.max_tables]
    
    def _keyword_match_tables(self, keywords: List[str], table_names: List[str]) -> List[tuple]:
        matches = []
        for table in table_names:
            score = 0
            table_lower = table.lower()
            for keyword in keywords:
                if keyword.lower() in table_lower or table_lower in keyword.lower():
                    score += 1
            if score > 0:
                matches.append((table, score / len(keywords) if keywords else 0))
        return sorted(matches, key=lambda x: x[1], reverse=True)
    
    async def _find_relevant_columns(
        self,
        question: str,
        extraction,
        schema: dict,
        tables: List[TableInfo]
    ) -> List[ColumnInfo]:
        columns = []
        table_names = [t.name for t in tables]
        
        for table_name in table_names:
            table_schema = schema.get('tables', {}).get(table_name, {})
            for col in table_schema.get('columns', []):
                col_name = col.get('name', '')
                relevance = self._calculate_column_relevance(
                    col_name, extraction, question
                )
                if relevance > 0:
                    columns.append(ColumnInfo(
                        table_name=table_name,
                        column_name=col_name,
                        data_type=col.get('type', 'unknown'),
                        relevance_score=relevance,
                        is_primary_key=col.get('primary_key', False),
                        is_foreign_key=col.get('foreign_key', False)
                    ))
        
        sorted_columns = sorted(columns, key=lambda x: x.relevance_score, reverse=True)
        return sorted_columns[:self.config.max_columns]
    
    def _calculate_column_relevance(self, column_name: str, extraction, question: str) -> float:
        score = 0
        col_lower = column_name.lower()
        
        for keyword in extraction.keywords:
            if keyword.lower() in col_lower:
                score += 0.3
        
        for entity in extraction.entities:
            if entity.lower() in col_lower:
                score += 0.5
        
        for agg in extraction.aggregations:
            if agg.lower() in col_lower:
                score += 0.4
        
        return min(score, 1.0)
    
    def _find_relationships(self, schema: dict, tables: List[TableInfo]) -> List[Relationship]:
        relationships = []
        table_names = set(t.name for t in tables)
        
        for table_name in table_names:
            table_schema = schema.get('tables', {}).get(table_name, {})
            for col in table_schema.get('columns', []):
                fk = col.get('foreign_key')
                if fk and fk.get('table') in table_names:
                    relationships.append(Relationship(
                        from_table=table_name,
                        from_column=col.get('name'),
                        to_table=fk.get('table'),
                        to_column=fk.get('column'),
                        relationship_type="foreign_key"
                    ))
        
        return relationships
