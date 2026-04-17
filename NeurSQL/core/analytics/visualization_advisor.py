from typing import List, Dict, Any
from dataclasses import dataclass
from loguru import logger

from NeurSQL.core.analytics.models import VisualizationSuggestion


class VisualizationAdvisor:
    """
    可视化建议器
    
    职责：
    1. 根据数据特征推荐图表类型
    2. 生成图表配置
    3. 提供可视化最佳实践
    """
    
    CHART_TYPES = {
        "line": {
            "name": "折线图",
            "best_for": ["trend", "time_series", "continuous"],
            "description": "适合展示数据随时间或连续变量的变化趋势"
        },
        "bar": {
            "name": "柱状图",
            "best_for": ["comparison", "categorical", "ranking"],
            "description": "适合比较不同类别的数值大小"
        },
        "pie": {
            "name": "饼图",
            "best_for": ["proportion", "percentage", "composition"],
            "description": "适合展示各部分占整体的比例"
        },
        "scatter": {
            "name": "散点图",
            "best_for": ["correlation", "distribution", "outlier"],
            "description": "适合展示两个变量之间的关系"
        },
        "area": {
            "name": "面积图",
            "best_for": ["trend", "cumulative", "volume"],
            "description": "适合展示累积量或体量的变化趋势"
        },
        "table": {
            "name": "数据表",
            "best_for": ["detail", "raw_data", "multi_dimension"],
            "description": "适合展示详细数据和多维数据"
        }
    }
    
    def suggest(
        self, 
        data: List[Dict], 
        analysis_context: Dict[str, Any]
    ) -> List[VisualizationSuggestion]:
        if not data:
            return []
        
        suggestions = []
        
        fields = self._analyze_fields(data)
        
        if self._has_time_dimension(fields):
            time_field = self._find_time_field(fields)
            numeric_fields = self._find_numeric_fields(data)
            
            if numeric_fields:
                suggestions.append(VisualizationSuggestion(
                    chart_type="line",
                    title="趋势变化图",
                    x_field=time_field,
                    y_field=numeric_fields[0],
                    reason="数据包含时间维度，适合用折线图展示趋势变化",
                    config=self._generate_line_chart_config(time_field, numeric_fields[0])
                ))
        
        if self._has_category_dimension(fields):
            category_field = self._find_category_field(fields)
            numeric_fields = self._find_numeric_fields(data)
            
            if numeric_fields:
                suggestions.append(VisualizationSuggestion(
                    chart_type="bar",
                    title="分类对比图",
                    x_field=category_field,
                    y_field=numeric_fields[0],
                    reason="数据包含分类维度，适合用柱状图进行对比",
                    config=self._generate_bar_chart_config(category_field, numeric_fields[0])
                ))
        
        numeric_fields = self._find_numeric_fields(data)
        if len(numeric_fields) >= 2:
            suggestions.append(VisualizationSuggestion(
                chart_type="scatter",
                title="相关性分析图",
                x_field=numeric_fields[0],
                y_field=numeric_fields[1],
                reason="数据包含多个数值字段，适合用散点图分析相关性",
                config=self._generate_scatter_chart_config(numeric_fields[0], numeric_fields[1])
            ))
        
        if self._is_proportion_data(data, numeric_fields):
            suggestions.append(VisualizationSuggestion(
                chart_type="pie",
                title="占比分布图",
                x_field="",
                y_field=numeric_fields[0] if numeric_fields else "",
                reason="数据适合展示各部分占比",
                config=self._generate_pie_chart_config(data, numeric_fields[0] if numeric_fields else "")
            ))
        
        suggestions.append(VisualizationSuggestion(
            chart_type="table",
            title="数据明细表",
            x_field="",
            y_field="",
            reason="适合查看详细数据",
            config={"columns": list(data[0].keys()) if data else []}
        ))
        
        suggestions = suggestions[:3]
        
        logger.info(f"[VisualizationAdvisor] 生成了 {len(suggestions)} 个可视化建议")
        
        return suggestions
    
    def _analyze_fields(self, data: List[Dict]) -> Dict[str, Any]:
        if not data:
            return {}
        
        first_row = data[0]
        if not isinstance(first_row, dict):
            return {}
        
        fields = {
            "all": list(first_row.keys()),
            "numeric": [],
            "categorical": [],
            "time": [],
            "unknown": []
        }
        
        for field, value in first_row.items():
            if isinstance(value, (int, float)):
                fields["numeric"].append(field)
            elif isinstance(value, str):
                if self._is_time_like(value):
                    fields["time"].append(field)
                elif self._is_categorical(value, data, field):
                    fields["categorical"].append(field)
                else:
                    fields["unknown"].append(field)
            else:
                fields["unknown"].append(field)
        
        return fields
    
    def _is_time_like(self, value: str) -> bool:
        import re
        
        time_patterns = [
            r'\d{4}-\d{2}-\d{2}',
            r'\d{4}/\d{2}/\d{2}',
            r'\d{2}-\d{2}-\d{4}',
            r'\d{2}/\d{2}/\d{4}',
            r'\d{4}年\d{1,2}月\d{1,2}日',
        ]
        
        for pattern in time_patterns:
            if re.search(pattern, value):
                return True
        
        return False
    
    def _is_categorical(self, value: str, data: List[Dict], field: str) -> bool:
        unique_values = set()
        for row in data[:100]:
            if isinstance(row, dict) and field in row:
                unique_values.add(str(row[field]))
        
        return len(unique_values) <= 20 and len(unique_values) < len(data) * 0.5
    
    def _has_time_dimension(self, fields: Dict[str, Any]) -> bool:
        return len(fields.get("time", [])) > 0
    
    def _has_category_dimension(self, fields: Dict[str, Any]) -> bool:
        return len(fields.get("categorical", [])) > 0
    
    def _find_time_field(self, fields: Dict[str, Any]) -> str:
        time_fields = fields.get("time", [])
        return time_fields[0] if time_fields else ""
    
    def _find_category_field(self, fields: Dict[str, Any]) -> str:
        categorical_fields = fields.get("categorical", [])
        return categorical_fields[0] if categorical_fields else ""
    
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
    
    def _is_proportion_data(self, data: List[Dict], numeric_fields: List[str]) -> bool:
        if not numeric_fields or not data:
            return False
        
        field = numeric_fields[0]
        values = []
        for row in data:
            if isinstance(row, dict) and field in row:
                try:
                    values.append(float(row[field]))
                except (ValueError, TypeError):
                    continue
        
        if not values:
            return False
        
        total = sum(values)
        if total > 0:
            all_positive = all(v >= 0 for v in values)
            reasonable_count = len(values) <= 10
            
            return all_positive and reasonable_count
        
        return False
    
    def _generate_line_chart_config(self, x_field: str, y_field: str) -> Dict[str, Any]:
        return {
            "xAxis": {"type": "category", "name": x_field},
            "yAxis": {"type": "value", "name": y_field},
            "series": [{"type": "line", "smooth": True}],
            "tooltip": {"trigger": "axis"},
            "legend": {"data": [y_field]}
        }
    
    def _generate_bar_chart_config(self, x_field: str, y_field: str) -> Dict[str, Any]:
        return {
            "xAxis": {"type": "category", "name": x_field},
            "yAxis": {"type": "value", "name": y_field},
            "series": [{"type": "bar"}],
            "tooltip": {"trigger": "axis"},
            "legend": {"data": [y_field]}
        }
    
    def _generate_scatter_chart_config(self, x_field: str, y_field: str) -> Dict[str, Any]:
        return {
            "xAxis": {"type": "value", "name": x_field},
            "yAxis": {"type": "value", "name": y_field},
            "series": [{"type": "scatter"}],
            "tooltip": {"trigger": "item"}
        }
    
    def _generate_pie_chart_config(self, data: List[Dict], value_field: str) -> Dict[str, Any]:
        return {
            "series": [{
                "type": "pie",
                "radius": "50%",
                "label": {"show": True, "formatter": "{b}: {d}%"}
            }],
            "tooltip": {"trigger": "item", "formatter": "{b}: {c} ({d}%)"}
        }
