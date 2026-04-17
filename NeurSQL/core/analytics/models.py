from dataclasses import dataclass
from typing import List, Dict, Any
from enum import Enum


class TrendType(Enum):
    INCREASING = "increasing"
    DECREASING = "decreasing"
    STABLE = "stable"
    FLUCTUATING = "fluctuating"


@dataclass
class TrendAnalysis:
    trend_type: TrendType
    slope: float
    r_squared: float
    change_rate: float
    prediction: List[float]
    confidence: float
    description: str = ""


@dataclass
class Anomaly:
    index: int
    value: float
    expected_value: float
    deviation: float
    severity: str
    possible_cause: str = ""


@dataclass
class AnomalyReport:
    anomalies: List[Anomaly]
    total_anomalies: int
    anomaly_rate: float


@dataclass
class Insight:
    type: str
    title: str
    description: str
    importance: str
    evidence: Dict[str, Any]
    recommendation: str = ""


@dataclass
class VisualizationSuggestion:
    chart_type: str
    title: str
    x_field: str
    y_field: str
    reason: str
    config: Dict[str, Any]


@dataclass
class AnalysisReport:
    report_id: str
    title: str
    created_at: str
    summary: str
    key_findings: List[str]
    trend_analysis: Dict[str, Any]
    anomaly_report: Dict[str, Any]
    insights: List[Dict[str, Any]]
    visualizations: List[Dict[str, Any]]
    recommendations: List[str]
    raw_data_summary: Dict[str, Any]
