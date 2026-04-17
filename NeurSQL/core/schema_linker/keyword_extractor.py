import re
from typing import List
from dataclasses import dataclass

from NeurSQL.core.schema_linker.models import ExtractionResult


@dataclass
class ExtractionConfig:
    aggregation_keywords: List[str] = None
    time_keywords: List[str] = None
    comparison_keywords: List[str] = None
    
    def __post_init__(self):
        if self.aggregation_keywords is None:
            self.aggregation_keywords = [
                "总数", "数量", "平均", "最大", "最小", "总和", "合计",
                "count", "sum", "avg", "max", "min", "total", "average"
            ]
        if self.time_keywords is None:
            self.time_keywords = [
                "今天", "昨天", "本周", "上周", "本月", "上月", "今年", "去年",
                "最近", "tomorrow", "yesterday", "week", "month", "year"
            ]
        if self.comparison_keywords is None:
            self.comparison_keywords = [
                "大于", "小于", "等于", "高于", "低于", "超过", "不足",
                ">", "<", "=", ">=", "<=", "more", "less", "equal"
            ]


class KeywordExtractor:
    def __init__(self, config: ExtractionConfig = None):
        self.config = config or ExtractionConfig()
    
    def extract(self, question: str) -> ExtractionResult:
        keywords = self._extract_keywords(question)
        entities = self._extract_entities(question)
        numbers = self._extract_numbers(question)
        dates = self._extract_dates(question)
        aggregations = self._extract_aggregations(question)
        
        return ExtractionResult(
            keywords=keywords,
            entities=entities,
            numbers=numbers,
            dates=dates,
            aggregations=aggregations
        )
    
    def _extract_keywords(self, question: str) -> List[str]:
        words = re.findall(r'[\u4e00-\u9fa5]+|[a-zA-Z]+', question)
        return [w for w in words if len(w) > 1]
    
    def _extract_entities(self, question: str) -> List[str]:
        quoted = re.findall(r'["\']([^"\']+)["\']', question)
        quoted += re.findall(r'"([^"]+)"', question)
        return quoted
    
    def _extract_numbers(self, question: str) -> List[str]:
        return re.findall(r'\d+(?:\.\d+)?', question)
    
    def _extract_dates(self, question: str) -> List[str]:
        date_patterns = [
            r'\d{4}[-/]\d{1,2}[-/]\d{1,2}',
            r'\d{1,2}[-/]\d{1,2}[-/]\d{4}',
            r'\d{4}年\d{1,2}月\d{1,2}日',
        ]
        dates = []
        for pattern in date_patterns:
            dates.extend(re.findall(pattern, question))
        return dates
    
    def _extract_aggregations(self, question: str) -> List[str]:
        question_lower = question.lower()
        found = []
        for kw in self.config.aggregation_keywords:
            if kw.lower() in question_lower:
                found.append(kw)
        return found
