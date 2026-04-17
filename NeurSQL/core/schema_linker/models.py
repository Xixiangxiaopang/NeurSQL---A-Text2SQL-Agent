from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class TableInfo:
    name: str
    description: Optional[str] = None
    relevance_score: float = 0.0
    match_type: str = "unknown"


@dataclass
class ColumnInfo:
    table_name: str
    column_name: str
    data_type: str
    description: Optional[str] = None
    relevance_score: float = 0.0
    is_primary_key: bool = False
    is_foreign_key: bool = False


@dataclass
class Relationship:
    from_table: str
    from_column: str
    to_table: str
    to_column: str
    relationship_type: str = "foreign_key"


@dataclass
class LinkedSchema:
    tables: List[TableInfo]
    columns: List[ColumnInfo]
    relationships: List[Relationship]
    total_score: float = 0.0
    
    def to_prompt_string(self) -> str:
        lines = ["相关表："]
        for t in self.tables:
            lines.append(f"  - {t.name} (相关度: {t.relevance_score:.2f})")
        
        lines.append("\n相关字段：")
        for c in self.columns:
            lines.append(f"  - {c.table_name}.{c.column_name} ({c.data_type})")
        
        if self.relationships:
            lines.append("\n表关系：")
            for r in self.relationships:
                lines.append(f"  - {r.from_table}.{r.from_column} -> {r.to_table}.{r.to_column}")
        
        return "\n".join(lines)


@dataclass
class ExtractionResult:
    keywords: List[str]
    entities: List[str]
    numbers: List[str]
    dates: List[str]
    aggregations: List[str]
