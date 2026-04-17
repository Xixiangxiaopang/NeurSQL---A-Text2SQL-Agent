from typing import List, Dict, Any, Optional
from datetime import datetime
import uuid
from loguru import logger

from NeurSQL.config.settings import Settings
from NeurSQL.core.analytics.models import (
    AnalysisReport, Insight, VisualizationSuggestion,
    TrendAnalysis, AnomalyReport
)


class ReportBuilder:
    """
    报告构建器
    
    职责：
    1. 整合所有分析结果
    2. 生成结构化报告
    3. 支持多种输出格式
    """
    
    def __init__(self, settings: Settings):
        self.settings = settings
    
    def build(
        self,
        question: str,
        data: List[Dict],
        trend_analysis: TrendAnalysis,
        anomaly_report: AnomalyReport,
        insights: List[Insight],
        visualizations: List[VisualizationSuggestion]
    ) -> AnalysisReport:
        report_id = f"rpt_{uuid.uuid4().hex[:8]}"
        created_at = datetime.now().isoformat()
        
        summary = self._generate_summary(question, insights)
        
        key_findings = self._extract_key_findings(insights)
        
        trend_dict = self._format_trend_analysis(trend_analysis)
        
        anomaly_dict = self._format_anomaly_report(anomaly_report)
        
        insights_list = self._format_insights(insights)
        
        visualizations_list = self._format_visualizations(visualizations)
        
        recommendations = self._generate_recommendations(insights)
        
        raw_data_summary = self._generate_raw_data_summary(data)
        
        report = AnalysisReport(
            report_id=report_id,
            title=f"数据分析报告: {question}",
            created_at=created_at,
            summary=summary,
            key_findings=key_findings,
            trend_analysis=trend_dict,
            anomaly_report=anomaly_dict,
            insights=insights_list,
            visualizations=visualizations_list,
            recommendations=recommendations,
            raw_data_summary=raw_data_summary
        )
        
        logger.info(f"[ReportBuilder] 构建报告: {report_id}")
        
        return report
    
    def _generate_summary(self, question: str, insights: List[Insight]) -> str:
        if not insights:
            return f"针对问题「{question}」的分析报告已生成。"
        
        high_importance = [i for i in insights if i.importance == "high"]
        medium_importance = [i for i in insights if i.importance == "medium"]
        
        summary_parts = [f"针对问题「{question}」的分析报告。"]
        
        if high_importance:
            summary_parts.append(f"发现 {len(high_importance)} 个重要洞察")
        
        if medium_importance:
            summary_parts.append(f"{len(medium_importance)} 个中等重要发现")
        
        if high_importance:
            summary_parts.append(f"。主要发现：{high_importance[0].title}")
        
        return "".join(summary_parts)
    
    def _extract_key_findings(self, insights: List[Insight]) -> List[str]:
        findings = []
        
        for insight in insights:
            if insight.importance == "high":
                findings.append(f"🔴 {insight.title}")
            elif insight.importance == "medium":
                findings.append(f"🟡 {insight.title}")
            else:
                findings.append(f"🟢 {insight.title}")
        
        return findings[:5]
    
    def _format_trend_analysis(self, trend_analysis: TrendAnalysis) -> Dict[str, Any]:
        return {
            "trend_type": trend_analysis.trend_type.value,
            "slope": trend_analysis.slope,
            "r_squared": trend_analysis.r_squared,
            "change_rate": trend_analysis.change_rate,
            "confidence": trend_analysis.confidence,
            "description": trend_analysis.description,
            "prediction": trend_analysis.prediction
        }
    
    def _format_anomaly_report(self, anomaly_report: AnomalyReport) -> Dict[str, Any]:
        return {
            "total_anomalies": anomaly_report.total_anomalies,
            "anomaly_rate": anomaly_report.anomaly_rate,
            "anomalies": [
                {
                    "index": a.index,
                    "value": a.value,
                    "expected_value": a.expected_value,
                    "deviation": a.deviation,
                    "severity": a.severity,
                    "possible_cause": a.possible_cause
                }
                for a in anomaly_report.anomalies[:10]
            ]
        }
    
    def _format_insights(self, insights: List[Insight]) -> List[Dict[str, Any]]:
        return [
            {
                "type": insight.type,
                "title": insight.title,
                "description": insight.description,
                "importance": insight.importance,
                "evidence": insight.evidence,
                "recommendation": insight.recommendation
            }
            for insight in insights
        ]
    
    def _format_visualizations(self, visualizations: List[VisualizationSuggestion]) -> List[Dict[str, Any]]:
        return [
            {
                "chart_type": viz.chart_type,
                "title": viz.title,
                "x_field": viz.x_field,
                "y_field": viz.y_field,
                "reason": viz.reason,
                "config": viz.config
            }
            for viz in visualizations
        ]
    
    def _generate_recommendations(self, insights: List[Insight]) -> List[str]:
        recommendations = []
        
        for insight in insights:
            if insight.recommendation:
                recommendations.append(insight.recommendation)
        
        seen = set()
        unique_recommendations = []
        for rec in recommendations:
            if rec not in seen:
                seen.add(rec)
                unique_recommendations.append(rec)
        
        return unique_recommendations[:5]
    
    def _generate_raw_data_summary(self, data: List[Dict]) -> Dict[str, Any]:
        if not data:
            return {"row_count": 0}
        
        summary = {
            "row_count": len(data),
            "column_count": len(data[0]) if data else 0
        }
        
        if data and isinstance(data[0], dict):
            summary["columns"] = list(data[0].keys())
        
        numeric_fields = self._find_numeric_fields(data)
        if numeric_fields:
            for field in numeric_fields[:3]:
                values = []
                for row in data:
                    if isinstance(row, dict) and field in row:
                        try:
                            values.append(float(row[field]))
                        except (ValueError, TypeError):
                            continue
                
                if values:
                    summary[f"{field}_stats"] = {
                        "min": min(values),
                        "max": max(values),
                        "mean": sum(values) / len(values),
                        "count": len(values)
                    }
        
        return summary
    
    def _find_numeric_fields(self, data: List[Dict]) -> List[str]:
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
    
    def to_markdown(self, report: AnalysisReport) -> str:
        lines = []
        
        lines.append(f"# {report.title}")
        lines.append("")
        lines.append(f"> 报告ID: {report.report_id}")
        lines.append(f"> 生成时间: {report.created_at}")
        lines.append("")
        
        lines.append("## 概述")
        lines.append("")
        lines.append(report.summary)
        lines.append("")
        
        if report.key_findings:
            lines.append("## 关键发现")
            lines.append("")
            for finding in report.key_findings:
                lines.append(f"- {finding}")
            lines.append("")
        
        if report.trend_analysis.get("description"):
            lines.append("## 趋势分析")
            lines.append("")
            lines.append(f"**趋势类型**: {report.trend_analysis.get('trend_type', 'unknown')}")
            lines.append(f"**变化率**: {report.trend_analysis.get('change_rate', 0):.1%}")
            lines.append(f"**描述**: {report.trend_analysis.get('description', '')}")
            lines.append("")
        
        if report.anomaly_report.get("total_anomalies", 0) > 0:
            lines.append("## 异常检测")
            lines.append("")
            lines.append(f"**异常数量**: {report.anomaly_report.get('total_anomalies', 0)}")
            lines.append(f"**异常率**: {report.anomaly_report.get('anomaly_rate', 0):.1%}")
            lines.append("")
        
        if report.insights:
            lines.append("## 洞察详情")
            lines.append("")
            for i, insight in enumerate(report.insights, 1):
                importance_icon = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(
                    insight.get("importance", "low"), "⚪"
                )
                lines.append(f"### {importance_icon} {insight.get('title', '')}")
                lines.append("")
                lines.append(insight.get("description", ""))
                lines.append("")
                if insight.get("recommendation"):
                    lines.append(f"**建议**: {insight.get('recommendation')}")
                    lines.append("")
        
        if report.visualizations:
            lines.append("## 可视化建议")
            lines.append("")
            for viz in report.visualizations:
                lines.append(f"- **{viz.get('title', '')}** ({viz.get('chart_type', '')})")
                lines.append(f"  - {viz.get('reason', '')}")
            lines.append("")
        
        if report.recommendations:
            lines.append("## 行动建议")
            lines.append("")
            for i, rec in enumerate(report.recommendations, 1):
                lines.append(f"{i}. {rec}")
            lines.append("")
        
        return "\n".join(lines)
    
    def to_html(self, report: AnalysisReport) -> str:
        html = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>{report.title}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            max-width: 800px;
            margin: 0 auto;
            padding: 20px;
            line-height: 1.6;
        }}
        h1 {{ color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px; }}
        h2 {{ color: #34495e; margin-top: 30px; }}
        h3 {{ color: #7f8c8d; }}
        .meta {{ color: #95a5a6; font-size: 0.9em; }}
        .finding {{ padding: 10px; margin: 10px 0; background: #f8f9fa; border-radius: 5px; }}
        .high {{ border-left: 4px solid #e74c3c; }}
        .medium {{ border-left: 4px solid #f39c12; }}
        .low {{ border-left: 4px solid #27ae60; }}
        .recommendation {{ background: #e8f4f8; padding: 10px; margin: 5px 0; border-radius: 5px; }}
    </style>
</head>
<body>
    <h1>{report.title}</h1>
    <p class="meta">报告ID: {report.report_id} | 生成时间: {report.created_at}</p>
    
    <h2>概述</h2>
    <p>{report.summary}</p>
    
    <h2>关键发现</h2>
    {''.join(f'<div class="finding">{f}</div>' for f in report.key_findings)}
    
    <h2>趋势分析</h2>
    <p><strong>趋势类型</strong>: {report.trend_analysis.get('trend_type', 'unknown')}</p>
    <p><strong>变化率</strong>: {report.trend_analysis.get('change_rate', 0):.1%}</p>
    <p><strong>描述</strong>: {report.trend_analysis.get('description', '')}</p>
    
    <h2>洞察详情</h2>
    {''.join(f'<div class="finding {i.get("importance", "low")}"><h3>{i.get("title", "")}</h3><p>{i.get("description", "")}</p></div>' for i in report.insights)}
    
    <h2>行动建议</h2>
    {''.join(f'<div class="recommendation">{i+1}. {r}</div>' for i, r in enumerate(report.recommendations))}
</body>
</html>
"""
        return html
    
    def to_json(self, report: AnalysisReport) -> Dict[str, Any]:
        return {
            "report_id": report.report_id,
            "title": report.title,
            "created_at": report.created_at,
            "summary": report.summary,
            "key_findings": report.key_findings,
            "trend_analysis": report.trend_analysis,
            "anomaly_report": report.anomaly_report,
            "insights": report.insights,
            "visualizations": report.visualizations,
            "recommendations": report.recommendations,
            "raw_data_summary": report.raw_data_summary
        }
