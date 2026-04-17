from typing import List, Dict, Any, Optional
from loguru import logger
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from NeurSQL.config.settings import Settings
from NeurSQL.core.analytics.models import (
    Insight, TrendAnalysis, AnomalyReport
)


INSIGHT_GENERATION_PROMPT = """你是一个数据分析专家。请根据以下数据分析结果生成业务洞察。

## 数据概述
{data_summary}

## 趋势分析
{trend_analysis}

## 异常检测
{anomaly_report}

## 统计信息
{statistics}

## 要求
1. 提取 3-5 个关键洞察
2. 每个洞察包含：发现、影响、建议
3. 使用业务语言而非技术术语
4. 按重要性排序
5. 以 JSON 格式返回

## 输出格式
{{
    "insights": [
        {{
            "type": "trend/anomaly/comparison/correlation",
            "title": "洞察标题",
            "description": "详细描述",
            "importance": "high/medium/low",
            "evidence": {{
                "key_metric": "value",
                "change": "变化描述"
            }},
            "recommendation": "行动建议"
        }}
    ]
}}

请生成洞察："""


class InsightGenerator:
    """
    洞察生成器
    
    职责：
    1. 从数据中提取关键洞察
    2. 生成业务建议
    3. 评估洞察重要性
    """
    
    def __init__(self, settings: Settings, max_insights: int = 5):
        self.settings = settings
        self.max_insights = max_insights
        self._llm: Optional[ChatOpenAI] = None
    
    @property
    def llm(self) -> ChatOpenAI:
        if self._llm is None:
            if not self.settings.openai_api_key:
                raise ValueError(
                    "API 密钥未配置。请在前端配置页面设置 LLM API Key，"
                    "或编辑 ~/.NeurSQL/config.yaml 文件添加 openai_api_key。"
                )
            self._llm = ChatOpenAI(
                model=self.settings.llm_model,
                openai_api_key=self.settings.openai_api_key,
                openai_api_base=self.settings.openai_api_base,
                temperature=0.3
            )
        return self._llm
    
    async def generate(
        self,
        data: List[Dict],
        trend_analysis: TrendAnalysis,
        anomaly_report: AnomalyReport,
        question: str
    ) -> List[Insight]:
        if not data:
            return []
        
        insights = []
        
        trend_insight = self._generate_trend_insight(trend_analysis)
        if trend_insight:
            insights.append(trend_insight)
        
        anomaly_insights = self._generate_anomaly_insights(anomaly_report)
        insights.extend(anomaly_insights)
        
        if len(insights) < self.max_insights:
            try:
                llm_insights = await self._generate_llm_insights(
                    data, trend_analysis, anomaly_report, question
                )
                insights.extend(llm_insights)
            except Exception as e:
                logger.warning(f"[InsightGenerator] LLM 洞察生成失败: {e}")
        
        insights = self._rank_importance(insights)[:self.max_insights]
        
        logger.info(f"[InsightGenerator] 生成了 {len(insights)} 个洞察")
        
        return insights
    
    def _generate_trend_insight(self, trend_analysis: TrendAnalysis) -> Optional[Insight]:
        if trend_analysis.trend_type.value == "stable":
            return None
        
        importance = "high" if abs(trend_analysis.change_rate) > 0.3 else "medium"
        
        direction = "增长" if trend_analysis.trend_type.value == "increasing" else "下降"
        
        return Insight(
            type="trend",
            title=f"数据呈现{direction}趋势",
            description=trend_analysis.description,
            importance=importance,
            evidence={
                "change_rate": f"{trend_analysis.change_rate:.1%}",
                "confidence": f"{trend_analysis.confidence:.1%}",
                "r_squared": f"{trend_analysis.r_squared:.2f}"
            },
            recommendation=self._generate_trend_recommendation(trend_analysis)
        )
    
    def _generate_trend_recommendation(self, trend_analysis: TrendAnalysis) -> str:
        if trend_analysis.trend_type.value == "increasing":
            if trend_analysis.change_rate > 0.5:
                return "增长趋势显著，建议分析增长原因并考虑扩大投入"
            else:
                return "保持当前策略，持续监控趋势变化"
        else:
            if abs(trend_analysis.change_rate) > 0.5:
                return "下降趋势明显，建议立即分析原因并采取应对措施"
            else:
                return "关注下降趋势，预防进一步恶化"
    
    def _generate_anomaly_insights(self, anomaly_report: AnomalyReport) -> List[Insight]:
        insights = []
        
        high_severity_anomalies = [
            a for a in anomaly_report.anomalies if a.severity == "high"
        ]
        
        if high_severity_anomalies:
            insights.append(Insight(
                type="anomaly",
                title=f"发现 {len(high_severity_anomalies)} 个严重异常",
                description=f"数据中存在 {len(high_severity_anomalies)} 个严重异常点，需要立即关注",
                importance="high",
                evidence={
                    "anomaly_count": len(high_severity_anomalies),
                    "anomaly_rate": f"{anomaly_report.anomaly_rate:.1%}"
                },
                recommendation="建议立即调查异常原因，排除数据错误或业务问题"
            ))
        
        if anomaly_report.anomaly_rate > 0.1:
            insights.append(Insight(
                type="anomaly",
                title="数据波动较大",
                description=f"异常率达到 {anomaly_report.anomaly_rate:.1%}，数据稳定性较差",
                importance="medium",
                evidence={
                    "anomaly_rate": f"{anomaly_report.anomaly_rate:.1%}",
                    "total_anomalies": anomaly_report.total_anomalies
                },
                recommendation="建议分析数据波动原因，考虑是否需要数据清洗"
            ))
        
        return insights
    
    async def _generate_llm_insights(
        self,
        data: List[Dict],
        trend_analysis: TrendAnalysis,
        anomaly_report: AnomalyReport,
        question: str
    ) -> List[Insight]:
        data_summary = self._generate_data_summary(data)
        trend_info = self._format_trend_info(trend_analysis)
        anomaly_info = self._format_anomaly_info(anomaly_report)
        statistics = self._calculate_statistics(data)
        
        prompt = INSIGHT_GENERATION_PROMPT.format(
            data_summary=data_summary,
            trend_analysis=trend_info,
            anomaly_report=anomaly_info,
            statistics=statistics
        )
        
        try:
            response = self.llm.invoke([
                SystemMessage(content="你是一个数据分析专家，擅长从数据中发现业务洞察。"),
                HumanMessage(content=prompt)
            ])
            
            return self._parse_llm_response(response.content)
        except Exception as e:
            logger.error(f"[InsightGenerator] LLM 调用失败: {e}")
            return []
    
    def _generate_data_summary(self, data: List[Dict]) -> str:
        if not data:
            return "无数据"
        
        summary = f"数据总量: {len(data)} 条记录\n"
        
        if data:
            first_row = data[0]
            if isinstance(first_row, dict):
                summary += f"字段: {', '.join(first_row.keys())}\n"
        
        return summary
    
    def _format_trend_info(self, trend_analysis: TrendAnalysis) -> str:
        return f"""趋势类型: {trend_analysis.trend_type.value}
变化率: {trend_analysis.change_rate:.1%}
置信度: {trend_analysis.confidence:.1%}
描述: {trend_analysis.description}"""
    
    def _format_anomaly_info(self, anomaly_report: AnomalyReport) -> str:
        if not anomaly_report.anomalies:
            return "未检测到异常"
        
        info = f"异常数量: {anomaly_report.total_anomalies}\n"
        info += f"异常率: {anomaly_report.anomaly_rate:.1%}\n"
        
        high_severity = sum(1 for a in anomaly_report.anomalies if a.severity == "high")
        info += f"严重异常: {high_severity} 个\n"
        
        return info
    
    def _calculate_statistics(self, data: List[Dict]) -> str:
        if not data:
            return "无统计数据"
        
        stats = []
        
        numeric_fields = self._find_numeric_fields(data)
        
        for field in numeric_fields[:3]:
            values = []
            for row in data:
                if isinstance(row, dict) and field in row:
                    try:
                        values.append(float(row[field]))
                    except (ValueError, TypeError):
                        continue
            
            if values:
                mean_val = sum(values) / len(values)
                min_val = min(values)
                max_val = max(values)
                
                stats.append(f"{field}: 平均值={mean_val:.2f}, 最小值={min_val:.2f}, 最大值={max_val:.2f}")
        
        return "\n".join(stats) if stats else "无统计数据"
    
    def _find_numeric_fields(self, data: List[Dict]) -> List[str]:
        numeric_fields = []
        
        if not data:
            return numeric_fields
        
        first_row = data[0]
        if not isinstance(first_row, dict):
            return numeric_fields
        
        for field, value in first_row.items():
            if isinstance(value, (int, float)):
                numeric_fields.append(field)
            elif isinstance(value, str):
                try:
                    float(value)
                    numeric_fields.append(field)
                except ValueError:
                    continue
        
        return numeric_fields
    
    def _parse_llm_response(self, response: str) -> List[Insight]:
        import json
        
        insights = []
        
        try:
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0]
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0]
            else:
                json_str = response
            
            data = json.loads(json_str.strip())
            
            for item in data.get("insights", []):
                insights.append(Insight(
                    type=item.get("type", "unknown"),
                    title=item.get("title", ""),
                    description=item.get("description", ""),
                    importance=item.get("importance", "medium"),
                    evidence=item.get("evidence", {}),
                    recommendation=item.get("recommendation", "")
                ))
        except json.JSONDecodeError as e:
            logger.warning(f"[InsightGenerator] JSON 解析失败: {e}")
        except Exception as e:
            logger.error(f"[InsightGenerator] 解析响应失败: {e}")
        
        return insights
    
    def _rank_importance(self, insights: List[Insight]) -> List[Insight]:
        importance_order = {"high": 0, "medium": 1, "low": 2}
        
        return sorted(
            insights,
            key=lambda x: importance_order.get(x.importance, 3)
        )
