from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from loguru import logger

from NeurSQL.core.analytics.models import TrendAnalysis, TrendType


class TrendAnalyzer:
    """
    趋势分析器
    
    职责：
    1. 识别数据趋势方向
    2. 计算变化率
    3. 预测未来走势
    """
    
    def __init__(self, prediction_periods: int = 3):
        self.prediction_periods = prediction_periods
    
    def analyze(
        self, 
        data: List[Dict], 
        value_field: str, 
        time_field: Optional[str] = None
    ) -> TrendAnalysis:
        if not data:
            return TrendAnalysis(
                trend_type=TrendType.STABLE,
                slope=0.0,
                r_squared=0.0,
                change_rate=0.0,
                prediction=[],
                confidence=0.0,
                description="无数据"
            )
        
        values = self._extract_values(data, value_field)
        
        if len(values) < 2:
            return TrendAnalysis(
                trend_type=TrendType.STABLE,
                slope=0.0,
                r_squared=0.0,
                change_rate=0.0,
                prediction=[],
                confidence=0.0,
                description="数据点不足"
            )
        
        slope, r_squared = self._fit_linear(values)
        
        trend_type = self._determine_trend_type(slope, r_squared)
        
        change_rate = self._calculate_change_rate(values)
        
        prediction = self._predict_next(values, self.prediction_periods)
        
        confidence = self._calculate_confidence(r_squared, len(values))
        
        description = self._generate_description(trend_type, change_rate, r_squared)
        
        logger.info(f"[TrendAnalyzer] 趋势分析: {trend_type.value}, 变化率: {change_rate:.2%}")
        
        return TrendAnalysis(
            trend_type=trend_type,
            slope=slope,
            r_squared=r_squared,
            change_rate=change_rate,
            prediction=prediction,
            confidence=confidence,
            description=description
        )
    
    def _extract_values(self, data: List[Dict], value_field: str) -> List[float]:
        values = []
        for item in data:
            if isinstance(item, dict):
                value = item.get(value_field)
            elif hasattr(item, value_field):
                value = getattr(item, value_field)
            else:
                continue
            
            if value is not None:
                try:
                    values.append(float(value))
                except (ValueError, TypeError):
                    continue
        
        return values
    
    def _fit_linear(self, values: List[float]) -> tuple:
        n = len(values)
        if n < 2:
            return 0.0, 0.0
        
        x = list(range(n))
        y = values
        
        x_mean = sum(x) / n
        y_mean = sum(y) / n
        
        numerator = sum((x[i] - x_mean) * (y[i] - y_mean) for i in range(n))
        denominator = sum((x[i] - x_mean) ** 2 for i in range(n))
        
        if denominator == 0:
            return 0.0, 0.0
        
        slope = numerator / denominator
        intercept = y_mean - slope * x_mean
        
        y_pred = [slope * xi + intercept for xi in x]
        
        ss_res = sum((y[i] - y_pred[i]) ** 2 for i in range(n))
        ss_tot = sum((y[i] - y_mean) ** 2 for i in range(n))
        
        r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0.0
        
        return slope, max(0.0, min(1.0, r_squared))
    
    def _determine_trend_type(self, slope: float, r_squared: float) -> TrendType:
        if r_squared < 0.3:
            return TrendType.FLUCTUATING
        
        if abs(slope) < 0.001:
            return TrendType.STABLE
        elif slope > 0:
            return TrendType.INCREASING
        else:
            return TrendType.DECREASING
    
    def _calculate_change_rate(self, values: List[float]) -> float:
        if len(values) < 2:
            return 0.0
        
        first_value = values[0]
        last_value = values[-1]
        
        if first_value == 0:
            return 0.0 if last_value == 0 else 1.0
        
        return (last_value - first_value) / first_value
    
    def _predict_next(self, values: List[float], periods: int) -> List[float]:
        if len(values) < 2:
            return []
        
        slope, _ = self._fit_linear(values)
        n = len(values)
        
        intercept = values[-1] - slope * (n - 1)
        
        predictions = []
        for i in range(1, periods + 1):
            pred = slope * (n - 1 + i) + intercept
            predictions.append(max(0, pred))
        
        return predictions
    
    def _calculate_confidence(self, r_squared: float, data_points: int) -> float:
        base_confidence = r_squared
        
        points_factor = min(data_points / 10.0, 1.0)
        
        return base_confidence * 0.7 + points_factor * 0.3
    
    def _generate_description(
        self, 
        trend_type: TrendType, 
        change_rate: float, 
        r_squared: float
    ) -> str:
        descriptions = {
            TrendType.INCREASING: "上升趋势",
            TrendType.DECREASING: "下降趋势",
            TrendType.STABLE: "稳定趋势",
            TrendType.FLUCTUATING: "波动趋势"
        }
        
        base_desc = descriptions.get(trend_type, "未知趋势")
        
        if trend_type in [TrendType.INCREASING, TrendType.DECREASING]:
            direction = "增长" if trend_type == TrendType.INCREASING else "下降"
            if abs(change_rate) > 0.5:
                base_desc += f"，显著{direction}（{abs(change_rate):.1%}）"
            elif abs(change_rate) > 0.1:
                base_desc += f"，中等{direction}（{abs(change_rate):.1%}）"
            else:
                base_desc += f"，轻微{direction}（{abs(change_rate):.1%}）"
        
        if r_squared > 0.8:
            base_desc += "，拟合度高"
        elif r_squared > 0.5:
            base_desc += "，拟合度中等"
        
        return base_desc
    
    def detect_seasonality(self, values: List[float]) -> bool:
        if len(values) < 12:
            return False
        
        n = len(values)
        mean_val = sum(values) / n
        
        variance = sum((v - mean_val) ** 2 for v in values) / n
        if variance == 0:
            return False
        
        autocorr = self._autocorrelation(values, 1)
        
        return abs(autocorr) > 0.5
    
    def _autocorrelation(self, values: List[float], lag: int) -> float:
        n = len(values)
        if n <= lag:
            return 0.0
        
        mean_val = sum(values) / n
        
        numerator = sum(
            (values[i] - mean_val) * (values[i - lag] - mean_val)
            for i in range(lag, n)
        )
        
        denominator = sum((v - mean_val) ** 2 for v in values)
        
        if denominator == 0:
            return 0.0
        
        return numerator / denominator
