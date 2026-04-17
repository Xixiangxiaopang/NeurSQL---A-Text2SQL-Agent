from typing import Optional, List
from loguru import logger

from NeurSQL.config.settings import Settings
from NeurSQL.core.skills.base import BaseSkill, SkillContext, SkillResult, SkillType
from NeurSQL.core.rag.client import LightRAGClient
from NeurSQL.core.analytics.trend_analyzer import TrendAnalyzer
from NeurSQL.core.analytics.anomaly_detector import AnomalyDetector
from NeurSQL.core.analytics.insight_generator import InsightGenerator
from NeurSQL.core.analytics.visualization_advisor import VisualizationAdvisor
from NeurSQL.core.analytics.report_builder import ReportBuilder
from NeurSQL.core.analytics.models import AnalysisReport


class AnalyticsSkill(BaseSkill):
    """
    数据分析技能
    
    执行查询并生成分析报告
    """
    
    def __init__(
        self, 
        settings: Settings, 
        rag_client: Optional[LightRAGClient] = None,
        sensitivity: float = 2.0,
        prediction_periods: int = 3,
        max_insights: int = 5
    ):
        self.settings = settings
        self.rag_client = rag_client
        self.sensitivity = sensitivity
        self.prediction_periods = prediction_periods
        self.max_insights = max_insights
        
        self.trend_analyzer = TrendAnalyzer(prediction_periods=prediction_periods)
        self.anomaly_detector = AnomalyDetector(sensitivity=sensitivity)
        self.insight_generator = InsightGenerator(settings, max_insights=max_insights)
        self.viz_advisor = VisualizationAdvisor()
        self.report_builder = ReportBuilder(settings)
    
    @property
    def name(self) -> str:
        return "data_analytics"
    
    @property
    def skill_type(self) -> SkillType:
        return SkillType.DATA_ANALYTICS
    
    @property
    def description(self) -> str:
        return "执行数据查询并生成分析报告，包含趋势分析、异常检测和可视化建议"
    
    async def execute(self, context: SkillContext) -> SkillResult:
        if not context.db_url:
            return SkillResult(
                success=False,
                skill_type=SkillType.DATA_ANALYTICS,
                response="未设置数据库连接，请先配置数据库。",
                error="NO_DATABASE"
            )
        
        query_result = await self._execute_query(context)
        
        if not query_result["success"]:
            return SkillResult(
                success=False,
                skill_type=SkillType.DATA_ANALYTICS,
                response=f"查询执行失败：{query_result.get('error', '未知错误')}",
                error="QUERY_FAILED",
                data={"sql": query_result.get("sql")}
            )
        
        data = query_result.get("result", {}).get("rows", [])
        sql = query_result.get("sql", "")
        
        if not data:
            return SkillResult(
                success=True,
                skill_type=SkillType.DATA_ANALYTICS,
                response="查询成功，但没有数据可供分析。",
                data={
                    "sql": sql,
                    "row_count": 0,
                    "report": None
                }
            )
        
        report = await self._analyze_data(
            question=context.user_input,
            data=data,
            sql=sql
        )
        
        explanation = self.report_builder.to_markdown(report)
        
        return SkillResult(
            success=True,
            skill_type=SkillType.DATA_ANALYTICS,
            response=explanation,
            data={
                "sql": sql,
                "row_count": len(data),
                "report": self.report_builder.to_json(report),
                "report_id": report.report_id
            }
        )
    
    async def _execute_query(self, context: SkillContext) -> dict:
        from NeurSQL.core.sql_generator import generate_sql
        from NeurSQL.core.executor import execute_sql
        from NeurSQL.core.safety import is_readonly
        
        schema_context = await self._get_schema_context(context)
        
        try:
            sql = generate_sql(context.user_input, context.db_url, schema_context)
        except Exception as e:
            logger.error(f"[AnalyticsSkill] SQL 生成失败: {e}")
            return {"success": False, "error": str(e)}
        
        if not is_readonly(sql):
            return {
                "success": False, 
                "error": "出于安全考虑，只允许执行只读查询（SELECT）",
                "sql": sql
            }
        
        result = execute_sql(context.db_url, sql)
        
        return {
            "success": result["success"],
            "sql": sql,
            "result": result,
            "error": result.get("error")
        }
    
    async def _get_schema_context(self, context: SkillContext) -> str:
        if context.use_rag and self.rag_client:
            try:
                schema_context = await self.rag_client.retrieve_relevant_schema(
                    context.user_input, 
                    context.db_url
                )
                if schema_context:
                    return schema_context
            except Exception as e:
                logger.warning(f"[AnalyticsSkill] RAG 检索失败: {e}")
        
        try:
            from NeurSQL.core.database_manager import DatabaseManager
            db_manager = DatabaseManager()
            return db_manager.get_schema(context.db_url)
        except Exception as e:
            logger.warning(f"[AnalyticsSkill] 获取 Schema 失败: {e}")
            return ""
    
    async def _analyze_data(
        self, 
        question: str, 
        data: List[dict], 
        sql: str
    ) -> AnalysisReport:
        numeric_fields = self._find_numeric_fields(data)
        
        if not numeric_fields:
            logger.warning("[AnalyticsSkill] 没有找到数值字段，无法进行深度分析")
            return self._create_basic_report(question, data, sql)
        
        primary_field = numeric_fields[0]
        
        trend_analysis = self.trend_analyzer.analyze(data, primary_field)
        
        anomaly_report = self.anomaly_detector.detect(data, primary_field)
        
        insights = await self.insight_generator.generate(
            data, trend_analysis, anomaly_report, question
        )
        
        visualizations = self.viz_advisor.suggest(data, {
            "trend_analysis": trend_analysis,
            "anomaly_report": anomaly_report
        })
        
        report = self.report_builder.build(
            question=question,
            data=data,
            trend_analysis=trend_analysis,
            anomaly_report=anomaly_report,
            insights=insights,
            visualizations=visualizations
        )
        
        logger.info(f"[AnalyticsSkill] 分析报告生成完成: {report.report_id}")
        
        return report
    
    def _find_numeric_fields(self, data: List[dict]) -> List[str]:
        if not data:
            return []
        
        first_row = data[0]
        if not isinstance(first_row, dict):
            return []
        
        numeric_fields = []
        for field, value in first_row.items():
            if isinstance(value, (int, float)):
                numeric_fields.append(field)
        
        return numeric_fields
    
    def _create_basic_report(
        self, 
        question: str, 
        data: List[dict], 
        sql: str
    ) -> AnalysisReport:
        from NeurSQL.core.analytics.models import TrendAnalysis, TrendType, AnomalyReport
        from datetime import datetime
        import uuid
        
        return AnalysisReport(
            report_id=f"rpt_{uuid.uuid4().hex[:8]}",
            title=f"数据分析报告: {question}",
            created_at=datetime.now().isoformat(),
            summary=f"查询返回了 {len(data)} 条记录，但没有数值字段可供深度分析。",
            key_findings=[f"数据总量: {len(data)} 条记录"],
            trend_analysis={"trend_type": "unknown", "description": "无可分析的数值数据"},
            anomaly_report={"total_anomalies": 0, "anomaly_rate": 0.0},
            insights=[],
            visualizations=[],
            recommendations=["建议查询包含数值字段的数据以进行深度分析"],
            raw_data_summary={"row_count": len(data), "sql": sql}
        )
