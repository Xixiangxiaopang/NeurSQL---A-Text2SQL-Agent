from typing import List, Dict, Any
from dataclasses import dataclass
import math
from loguru import logger

from NeurSQL.core.analytics.models import Anomaly, AnomalyReport


class AnomalyDetector:
    """
    异常检测器
    
    职责：
    1. 检测数值异常
    2. 评估异常严重程度
    3. 推测可能原因
    """
    
    def __init__(self, sensitivity: float = 2.0):
        self.sensitivity = sensitivity
    
    def detect(self, data: List[Dict], value_field: str) -> AnomalyReport:
        if not data:
            return AnomalyReport(
                anomalies=[],
                total_anomalies=0,
                anomaly_rate=0.0
            )
        
        values = self._extract_values(data, value_field)
        
        if len(values) < 3:
            return AnomalyReport(
                anomalies=[],
                total_anomalies=0,
                anomaly_rate=0.0
            )
        
        z_score_anomalies = self._z_score_detection(values)
        iqr_anomalies = self._iqr_detection(values)
        
        anomaly_indices = set(z_score_anomalies) | set(iqr_anomalies)
        
        anomalies = []
        for idx in sorted(anomaly_indices):
            anomaly = self._create_anomaly(idx, values, data)
            if anomaly:
                anomalies.append(anomaly)
        
        anomaly_rate = len(anomalies) / len(values) if values else 0.0
        
        logger.info(f"[AnomalyDetector] 检测到 {len(anomalies)} 个异常，异常率: {anomaly_rate:.2%}")
        
        return AnomalyReport(
            anomalies=anomalies,
            total_anomalies=len(anomalies),
            anomaly_rate=anomaly_rate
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
    
    def _z_score_detection(self, values: List[float]) -> List[int]:
        n = len(values)
        if n < 3:
            return []
        
        mean_val = sum(values) / n
        variance = sum((v - mean_val) ** 2 for v in values) / n
        std_val = math.sqrt(variance)
        
        if std_val == 0:
            return []
        
        anomaly_indices = []
        for i, value in enumerate(values):
            z_score = abs(value - mean_val) / std_val
            if z_score > self.sensitivity:
                anomaly_indices.append(i)
        
        return anomaly_indices
    
    def _iqr_detection(self, values: List[float]) -> List[int]:
        n = len(values)
        if n < 4:
            return []
        
        sorted_values = sorted(values)
        
        q1_idx = n // 4
        q3_idx = (3 * n) // 4
        
        q1 = sorted_values[q1_idx]
        q3 = sorted_values[q3_idx]
        iqr = q3 - q1
        
        lower_bound = q1 - 1.5 * iqr
        upper_bound = q3 + 1.5 * iqr
        
        anomaly_indices = []
        for i, value in enumerate(values):
            if value < lower_bound or value > upper_bound:
                anomaly_indices.append(i)
        
        return anomaly_indices
    
    def _create_anomaly(
        self, 
        idx: int, 
        values: List[float], 
        data: List[Dict]
    ) -> Anomaly:
        value = values[idx]
        
        n = len(values)
        mean_val = sum(values) / n
        variance = sum((v - mean_val) ** 2 for v in values) / n
        std_val = math.sqrt(variance)
        
        expected_value = mean_val
        
        if std_val > 0:
            deviation = abs(value - mean_val) / std_val
        else:
            deviation = 0.0
        
        severity = self._assess_severity(deviation)
        
        possible_cause = self._infer_cause(value, mean_val, std_val, severity)
        
        return Anomaly(
            index=idx,
            value=value,
            expected_value=expected_value,
            deviation=deviation,
            severity=severity,
            possible_cause=possible_cause
        )
    
    def _assess_severity(self, deviation: float) -> str:
        if deviation > 3.0:
            return "high"
        elif deviation > 2.0:
            return "medium"
        else:
            return "low"
    
    def _infer_cause(
        self, 
        value: float, 
        mean: float, 
        std: float, 
        severity: str
    ) -> str:
        if severity == "high":
            if value > mean:
                return "数据异常偏高，可能是数据录入错误或特殊事件影响"
            else:
                return "数据异常偏低，可能是数据缺失或系统故障"
        elif severity == "medium":
            if value > mean:
                return "数据略高于正常范围，建议关注"
            else:
                return "数据略低于正常范围，建议关注"
        else:
            return "数据轻微偏离正常范围"
    
    def detect_by_percentage(
        self, 
        data: List[Dict], 
        value_field: str, 
        threshold: float = 0.5
    ) -> AnomalyReport:
        values = self._extract_values(data, value_field)
        
        if len(values) < 2:
            return AnomalyReport(
                anomalies=[],
                total_anomalies=0,
                anomaly_rate=0.0
            )
        
        mean_val = sum(values) / len(values)
        
        anomalies = []
        for i, value in enumerate(values):
            if mean_val > 0:
                pct_change = abs(value - mean_val) / mean_val
                if pct_change > threshold:
                    severity = "high" if pct_change > threshold * 2 else "medium"
                    anomalies.append(Anomaly(
                        index=i,
                        value=value,
                        expected_value=mean_val,
                        deviation=pct_change,
                        severity=severity,
                        possible_cause=f"与平均值偏差 {pct_change:.1%}"
                    ))
        
        return AnomalyReport(
            anomalies=anomalies,
            total_anomalies=len(anomalies),
            anomaly_rate=len(anomalies) / len(values) if values else 0.0
        )
