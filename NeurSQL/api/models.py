from typing import Optional, Dict, Any, List
from pydantic import BaseModel


class QueryRequest(BaseModel):
    question: str
    db_name: Optional[str] = None
    use_rag: Optional[bool] = True
    session_id: Optional[str] = None
    auto_fix: Optional[bool] = True
    max_retries: Optional[int] = 3


class AnalyzeRequest(BaseModel):
    question: str
    db_name: Optional[str] = None
    use_rag: Optional[bool] = True
    analysis_type: Optional[str] = "full"
    include_visualization: Optional[bool] = True
    output_format: Optional[str] = "markdown"


class CorrectionAttempt(BaseModel):
    attempt: int
    original_sql: str
    corrected_sql: str
    error: str
    error_type: str
    corrections: List[Dict[str, Any]] = []
    confidence: float
    time_ms: int


class ExecutionStepSummary(BaseModel):
    step_id: int
    description: str
    sql: str
    success: bool
    row_count: int
    execution_time_ms: int
    error: Optional[str] = None


class ExecutionPlanResponse(BaseModel):
    plan_id: str
    complexity: str
    step_count: int
    step_summaries: List[ExecutionStepSummary]
    total_time_ms: int


class TrendAnalysisResponse(BaseModel):
    trend_type: str
    slope: float
    r_squared: float
    change_rate: float
    confidence: float
    description: str
    prediction: List[float] = []


class AnomalyResponse(BaseModel):
    index: int
    value: float
    expected_value: float
    deviation: float
    severity: str
    possible_cause: str = ""


class AnomalyReportResponse(BaseModel):
    total_anomalies: int
    anomaly_rate: float
    anomalies: List[AnomalyResponse] = []


class InsightResponse(BaseModel):
    type: str
    title: str
    description: str
    importance: str
    evidence: Dict[str, Any]
    recommendation: str = ""


class VisualizationSuggestionResponse(BaseModel):
    chart_type: str
    title: str
    x_field: str
    y_field: str
    reason: str
    config: Dict[str, Any] = {}


class AnalysisReportResponse(BaseModel):
    report_id: str
    title: str
    created_at: str
    summary: str
    key_findings: List[str]
    trend_analysis: Optional[TrendAnalysisResponse] = None
    anomaly_report: Optional[AnomalyReportResponse] = None
    insights: List[InsightResponse] = []
    visualizations: List[VisualizationSuggestionResponse] = []
    recommendations: List[str] = []
    raw_data_summary: Dict[str, Any] = {}


class QueryResponse(BaseModel):
    success: bool
    sql: Optional[str] = None
    result: Optional[Dict[str, Any]] = None
    explanation: Optional[str] = None
    error: Optional[str] = None
    error_code: Optional[str] = None
    session_id: Optional[str] = None
    rewritten_question: Optional[str] = None
    corrections: Optional[List[CorrectionAttempt]] = None
    execution_plan: Optional[ExecutionPlanResponse] = None
    skill_type: Optional[str] = None
    report: Optional[AnalysisReportResponse] = None


class ConfigResponse(BaseModel):
    database_url: str
    openai_api_key: Optional[str] = None
    openai_api_base: str
    llm_model: str
    embedding_api_key: Optional[str] = None
    embedding_api_base: str
    embedding_model: str
    embedding_dim: int
    lightrag_enabled: bool
    sql_fixer_enabled: Optional[bool] = True
    sql_fixer_max_retries: Optional[int] = 3
    multi_step_enabled: Optional[bool] = True
    multi_step_max_steps: Optional[int] = 5
    multi_step_max_parallel: Optional[int] = 3
    analytics_enabled: Optional[bool] = True
    analytics_sensitivity: Optional[float] = 2.0
    analytics_prediction_periods: Optional[int] = 3


class ConfigUpdateRequest(BaseModel):
    database_url: Optional[str] = None
    openai_api_key: Optional[str] = None
    openai_api_base: Optional[str] = None
    llm_model: Optional[str] = None
    embedding_api_key: Optional[str] = None
    embedding_api_base: Optional[str] = None
    embedding_model: Optional[str] = None
    embedding_dim: Optional[int] = None
    lightrag_enabled: Optional[bool] = None
    sql_fixer_enabled: Optional[bool] = None
    sql_fixer_max_retries: Optional[int] = None
    multi_step_enabled: Optional[bool] = None
    multi_step_max_steps: Optional[int] = None
    multi_step_max_parallel: Optional[int] = None
    analytics_enabled: Optional[bool] = None
    analytics_sensitivity: Optional[float] = None
    analytics_prediction_periods: Optional[int] = None


class CorrectionRecord(BaseModel):
    id: str
    timestamp: str
    original_sql: str
    corrected_sql: str
    attempts: List[Dict[str, Any]]
    success: bool
    attempt_count: int


class CorrectionHistoryResponse(BaseModel):
    corrections: List[CorrectionRecord]
    total: int


class CorrectionStatisticsResponse(BaseModel):
    total_corrections: int
    successful_corrections: int
    failed_corrections: int
    success_rate: float
    avg_attempts: float


class ReportExportResponse(BaseModel):
    report_id: str
    format: str
    content: str
    filename: str


class ThinkingStep(BaseModel):
    step: str
    status: str
    message: str
    detail: Optional[str] = None


class StreamEvent(BaseModel):
    event: str
    data: Dict[str, Any]
