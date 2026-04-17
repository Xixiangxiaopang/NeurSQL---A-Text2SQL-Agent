"""
上下文处理器模块
实现紧凑上下文管理、追问判断、规则重写、LLM增强重写等功能
"""
import re
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass


@dataclass
class ParsedSQL:
    """SQL 解析结果"""
    tables: List[str]
    conditions: Dict[str, str]
    metric: Optional[str]
    select_columns: List[str]


class SQLParser:
    """SQL 解析器，从 SQL 中提取关键信息"""
    
    TABLE_PATTERN = re.compile(r'\bFROM\s+(\w+)', re.IGNORECASE)
    JOIN_TABLE_PATTERN = re.compile(r'\bJOIN\s+(\w+)', re.IGNORECASE)
    WHERE_PATTERN = re.compile(r'\bWHERE\s+(.+?)(?:\bGROUP BY\b|\bORDER BY\b|\bLIMIT\b|$)', re.IGNORECASE | re.DOTALL)
    AGGREGATE_PATTERN = re.compile(r'\b(SUM|AVG|COUNT|MAX|MIN)\s*\(\s*([\w\.]+)\s*\)', re.IGNORECASE)
    SELECT_COLUMNS_PATTERN = re.compile(r'\bSELECT\s+(.+?)\s+FROM\b', re.IGNORECASE | re.DOTALL)
    
    @classmethod
    def parse(cls, sql: str) -> ParsedSQL:
        """解析 SQL 语句，提取表名、条件、度量词等"""
        sql = sql.strip()
        
        tables = cls._extract_tables(sql)
        conditions = cls._extract_conditions(sql)
        metric = cls._extract_metric(sql)
        select_columns = cls._extract_select_columns(sql)
        
        return ParsedSQL(
            tables=tables,
            conditions=conditions,
            metric=metric,
            select_columns=select_columns
        )
    
    @classmethod
    def _extract_tables(cls, sql: str) -> List[str]:
        """提取表名"""
        tables = []
        
        from_match = cls.TABLE_PATTERN.search(sql)
        if from_match:
            tables.append(from_match.group(1))
        
        for join_match in cls.JOIN_TABLE_PATTERN.finditer(sql):
            tables.append(join_match.group(1))
        
        return list(set(tables))
    
    @classmethod
    def _extract_conditions(cls, sql: str) -> Dict[str, str]:
        """提取 WHERE 条件"""
        conditions = {}
        
        where_match = cls.WHERE_PATTERN.search(sql)
        if not where_match:
            return conditions
        
        where_clause = where_match.group(1).strip()
        
        simple_condition_pattern = re.compile(
            r"(\w+)\s*(?:=|!=|<>|>|<|>=|<=|LIKE|like)\s*['\"]?([^'\"\s\)]+)['\"]?",
            re.IGNORECASE
        )
        
        for match in simple_condition_pattern.finditer(where_clause):
            key = match.group(1)
            value = match.group(2)
            if key.lower() not in ('and', 'or', 'not', 'in', 'between', 'is', 'null'):
                conditions[key] = value
        
        return conditions
    
    @classmethod
    def _extract_metric(cls, sql: str) -> Optional[str]:
        """提取聚合度量"""
        agg_match = cls.AGGREGATE_PATTERN.search(sql)
        if agg_match:
            func = agg_match.group(1).upper()
            col = agg_match.group(2)
            return f"{func}({col})"
        return None
    
    @classmethod
    def _extract_select_columns(cls, sql: str) -> List[str]:
        """提取 SELECT 列"""
        select_match = cls.SELECT_COLUMNS_PATTERN.search(sql)
        if not select_match:
            return []
        
        columns_str = select_match.group(1).strip()
        if columns_str == '*':
            return ['*']
        
        columns = []
        for col in columns_str.split(','):
            col = col.strip()
            if col:
                alias_match = re.match(r'(.+?)\s+(?:AS|as)\s+(\w+)', col)
                if alias_match:
                    columns.append(alias_match.group(2))
                else:
                    columns.append(col.split('.')[-1] if '.' in col else col)
        
        return columns


class FollowUpDetector:
    """追问判断器"""
    
    FOLLOW_UP_PREFIXES = [
        '那', '那', '这个', '那个', '加上', '再加上',
        '还有', '然后', '接着', '换成', '改成'
    ]
    
    FOLLOW_UP_SUFFIXES = ['呢', '呢？', '呢']
    
    MAX_FOLLOW_UP_LENGTH = 15
    
    PURE_CHAT_KEYWORDS = [
        '你好', '您好', '嗨', 'hi', 'hello', 'hey',
        '谢谢', '感谢', 'thanks', 'thank',
        '再见', '拜拜', 'bye', 'goodbye',
        '早上好', '下午好', '晚上好',
        '好的', 'ok', '知道了', '嗯', '哦'
    ]
    
    DATA_QUESTION_KEYWORDS = [
        '为什么', '怎么', '怎么这样', '不对啊', '是不是错了',
        '什么意思', '解释一下', '为什么是', '怎么理解',
        '怎么会是', '怎么没', '怎么没有',
        '这个结果', '这个数据', '这个答案', '这个数'
    ]
    
    ABILITY_KEYWORDS = [
        '你能做什么', '你叫什么', '介绍一下', '怎么用', '如何使用',
        '帮助', 'help', '你是什么', '你的功能', '你会什么'
    ]
    
    SQL_RELATED_KEYWORDS = [
        '查询', '查找', '搜索', '显示', '列出',
        '统计', '计算', '求和', '计数', '平均',
        '最大', '最小', '总数', '数量',
        '订单', '用户', '商品', '销售', '库存',
        '最近', '今天', '昨天', '本周', '本月',
        '年', '月', '日', '周',
        '多少', '几个', '哪些', '什么'
    ]
    
    @classmethod
    def needs_context(cls, user_input: str, session) -> bool:
        """
        判断是否需要上下文
        返回: True 表示需要上下文，False 表示不需要
        """
        user_input_lower = user_input.strip().lower()
        
        for kw in cls.PURE_CHAT_KEYWORDS:
            if kw in user_input_lower or user_input_lower in kw:
                return False
        
        for kw in cls.DATA_QUESTION_KEYWORDS:
            if kw in user_input_lower:
                return True
        
        for kw in cls.ABILITY_KEYWORDS:
            if kw in user_input_lower:
                return False
        
        if session.has_valid_last_query():
            return True
        
        return False
    
    @classmethod
    def is_follow_up(cls, user_input: str, session) -> bool:
        """
        判断是否是追问
        规则：
        1. 存在上一轮对话且上一轮生成了有效 SQL
        2. 不是纯闲聊
        3. 与上次查询有语义相关性，或以追问词开头/结尾
        """
        if not session.has_valid_last_query():
            return False
        
        user_input_lower = user_input.strip().lower()
        
        for kw in cls.PURE_CHAT_KEYWORDS:
            if kw in user_input_lower or user_input_lower in kw:
                return False
        
        for kw in cls.ABILITY_KEYWORDS:
            if kw in user_input_lower:
                return False
        
        has_prefix = any(user_input_lower.startswith(p) for p in cls.FOLLOW_UP_PREFIXES)
        has_suffix = any(user_input_lower.endswith(s) for s in cls.FOLLOW_UP_SUFFIXES)
        
        if has_prefix or has_suffix:
            return True
        
        if len(user_input_lower) <= cls.MAX_FOLLOW_UP_LENGTH:
            has_sql_keyword = any(kw in user_input_lower for kw in cls.SQL_RELATED_KEYWORDS)
            if not has_sql_keyword:
                return False
            
            last_question = session.context.get('last_question', '').lower()
            last_tables = session.context.get('last_tables', [])
            
            for table in last_tables:
                if table.lower() in user_input_lower:
                    return True
            
            for kw in cls.SQL_RELATED_KEYWORDS:
                if kw in user_input_lower and kw in last_question:
                    return True
        
        return False
    
    @classmethod
    def detect_follow_up_type(cls, user_input: str, session) -> str:
        """
        检测追问类型
        返回: 'reference' (指代消解), 'condition_add' (条件追加), 'attribute_switch' (属性切换)
        """
        user_input = user_input.strip()
        context = session.context
        
        if any(user_input.startswith(p) for p in ['加上', '再加上', '还有']):
            return 'condition_add'
        
        metric_keywords = ['销售额', '毛利率', '数量', '金额', '利润', '订单数',
                          '总数', '平均', '最大', '最小', '单价', '成本']
        
        has_metric_keyword = any(kw in user_input for kw in metric_keywords)
        
        if has_metric_keyword:
            if user_input.endswith('呢') or user_input.endswith('呢？') or user_input.endswith('呢'):
                return 'attribute_switch'
            return 'reference'
        
        if user_input.endswith('呢') or user_input.endswith('呢？') or user_input.endswith('呢'):
            return 'attribute_switch'
        
        return 'reference'


class QuestionRewriter:
    """问题重写器（支持规则快速路径 + LLM 增强）"""
    
    METRIC_KEYWORDS = {
        '销售额': ['销售额', '销售金额', '销售总额', '销售'],
        '毛利率': ['毛利率', '利润率', '毛利'],
        '数量': ['数量', '个数', '总数', '订单数'],
        '金额': ['金额', '总金额', '钱'],
        '利润': ['利润', '净利润', '盈利'],
        '平均': ['平均', '均值', 'avg'],
        '最大': ['最大', '最高', 'max'],
        '最小': ['最小', '最低', 'min'],
    }
    
    REGION_KEYWORDS = ['华东', '华南', '华北', '华中', '西南', '西北', '东北',
                       '北京', '上海', '广州', '深圳', '杭州', '南京', '成都', '武汉']
    
    TIME_KEYWORDS = ['今天', '昨天', '本周', '上周', '本月', '上月',
                     '最近', '今年', '去年', '一季度', '二季度', '三季度', '四季度',
                     '一周', '一月', '一年', '一个月', '一个周', '一个年']
    
    TABLE_ENTITY_KEYWORDS = {
        '订单': ['订单', 'order'],
        '用户': ['用户', 'user', '会员'],
        '商品': ['商品', 'product', '产品'],
        '销售': ['销售', 'sale', 'sell'],
        '库存': ['库存', 'stock', 'inventory'],
    }
    
    LLM_REWRITE_PROMPT = """你是一个问题改写助手。根据上下文信息，将用户的追问改写为完整、独立的问题。

## 上下文信息
{context_info}

## 用户当前输入
{user_input}

## 改写规则
1. 如果用户是在追问或补充之前的问题，结合上下文生成完整问题
2. 如果用户使用了代词（如"那"、"这个"、"那个"），替换为具体内容
3. 如果用户想修改条件（如时间范围），生成包含新条件的完整问题
4. 如果用户的问题本身是完整的，直接返回原问题
5. 只返回改写后的问题，不要添加任何解释

## 示例
上下文: 上次查询了订单表，问题是"查询最近一年的订单"
用户输入: "查询一周的"
改写: 查询最近一周的订单

上下文: 上次查询了销售额，问题是"2025年华东区销售额"
用户输入: "那毛利率呢"
改写: 2025年华东区毛利率

上下文: 上次查询了用户表，问题是"查询所有用户"
用户输入: "只要前10条"
改写: 查询用户表的前10条记录

## 改写后的问题"""

    @classmethod
    async def rewrite_with_llm(cls, user_input: str, session, settings=None) -> str:
        """
        使用 LLM 进行问题改写（推荐方式）
        """
        from loguru import logger
        
        context_info = cls._build_context_info(session)
        
        try:
            from langchain_openai import ChatOpenAI
            from langchain_core.messages import HumanMessage
            
            if settings is None:
                from NeurSQL.config.settings import Settings
                settings = Settings()
            
            if not settings.openai_api_key:
                logger.warning("[QuestionRewriter] API Key 未配置，使用规则改写")
                return cls.rewrite(user_input, session)
            
            llm = ChatOpenAI(
                model=settings.llm_model,
                openai_api_key=settings.openai_api_key,
                openai_api_base=settings.openai_api_base,
                temperature=0.1
            )
            
            prompt = cls.LLM_REWRITE_PROMPT.format(
                context_info=context_info,
                user_input=user_input
            )
            
            response = await llm.ainvoke([HumanMessage(content=prompt)])
            rewritten = response.content.strip()
            
            if rewritten and len(rewritten) > 0:
                logger.info(f"[QuestionRewriter] LLM改写: '{user_input}' -> '{rewritten}'")
                return rewritten
            else:
                return user_input
                
        except Exception as e:
            logger.warning(f"[QuestionRewriter] LLM改写失败: {e}，使用规则改写")
            return cls.rewrite(user_input, session)
    
    @classmethod
    def _build_context_info(cls, session) -> str:
        """构建上下文信息字符串"""
        context = session.context
        parts = []
        
        if context.get('last_question'):
            parts.append(f"上次问题: {context['last_question']}")
        
        if context.get('last_tables'):
            tables = context['last_tables']
            if isinstance(tables, list):
                parts.append(f"涉及的表: {', '.join(tables)}")
            else:
                parts.append(f"涉及的表: {tables}")
        
        if context.get('last_sql'):
            sql = context['last_sql']
            if len(sql) > 200:
                sql = sql[:200] + "..."
            parts.append(f"上次SQL: {sql}")
        
        if context.get('last_action_type'):
            parts.append(f"查询类型: {context['last_action_type']}")
        
        if context.get('last_conditions'):
            conds = context['last_conditions']
            if isinstance(conds, dict) and conds:
                cond_str = ', '.join([f"{k}={v}" for k, v in conds.items()])
                parts.append(f"筛选条件: {cond_str}")
        
        return '\n'.join(parts) if parts else "（无上下文信息）"
    
    @classmethod
    def rewrite(cls, user_input: str, session) -> str:
        """
        规则改写（快速路径，不依赖 LLM）
        """
        follow_up_type = FollowUpDetector.detect_follow_up_type(user_input, session)
        
        if follow_up_type == 'condition_add':
            return cls._rewrite_condition_add(user_input, session)
        elif follow_up_type == 'attribute_switch':
            return cls._rewrite_attribute_switch(user_input, session)
        else:
            return cls._rewrite_reference(user_input, session)
    
    @classmethod
    def _rewrite_reference(cls, user_input: str, session) -> str:
        """
        指代消解重写
        示例: 上一轮"2025年华东区销售额" + 当前 "那毛利率呢" -> "2025年华东区毛利率"
        """
        context = session.context
        last_question = context.get('last_question', '')
        last_conditions = context.get('last_conditions', {})
        last_tables = context.get('last_tables', [])
        
        new_metric = cls._extract_metric_from_input(user_input)
        new_time = cls._extract_time_from_input(user_input)
        
        base_context = cls._build_base_context(
            last_question, last_conditions, last_tables, exclude_metric=bool(new_metric)
        )
        
        result_parts = []
        if base_context:
            result_parts.append(base_context)
        if new_time:
            result_parts.append(new_time)
        if new_metric:
            result_parts.append(new_metric)
        
        if result_parts:
            return ''.join(result_parts)
        
        return f"{base_context}{user_input}"
    
    @classmethod
    def _rewrite_condition_add(cls, user_input: str, session) -> str:
        """
        条件追加重写
        示例: 上一轮"销售额 year=2025" + 当前 "加上华南区" -> "销售额 year=2025 region=华南"
        """
        context = session.context
        last_question = context.get('last_question', '')
        last_conditions = context.get('last_conditions', {})
        last_tables = context.get('last_tables', [])
        
        new_entity = cls._extract_entity_from_input(user_input)
        
        base = cls._build_base_context(last_question, last_conditions, last_tables)
        
        if new_entity:
            return f"{base} {new_entity}"
        
        return base
    
    @classmethod
    def _rewrite_attribute_switch(cls, user_input: str, session) -> str:
        """
        属性切换重写
        示例: 上一轮"华东区销售额" + 当前 "那数量呢" -> "华东区数量"
        示例: 上一轮"查询最近一年的订单" + 当前 "查询一周的" -> "查询一周的订单"
        """
        context = session.context
        last_question = context.get('last_question', '')
        last_conditions = context.get('last_conditions', {})
        last_tables = context.get('last_tables', [])
        
        new_metric = cls._extract_metric_from_input(user_input)
        new_time = cls._extract_time_from_input(user_input)
        new_table_entity = cls._extract_table_entity_from_input(user_input)
        
        base_context = cls._build_base_context(
            last_question, last_conditions, last_tables,
            exclude_metric=bool(new_metric),
            exclude_time=bool(new_time)
        )
        
        result_parts = []
        if base_context:
            result_parts.append(base_context)
        if new_time:
            result_parts.append(new_time)
        if new_metric:
            result_parts.append(new_metric)
        if new_table_entity:
            result_parts.append(new_table_entity)
        
        if result_parts:
            return ''.join(result_parts)
        
        clean_input = user_input.replace('呢', '').replace('呢', '').replace('?', '')
        return f"{base_context}{clean_input}"
    
    @classmethod
    def _extract_metric_from_input(cls, user_input: str) -> Optional[str]:
        """从输入中提取度量词"""
        for metric, keywords in cls.METRIC_KEYWORDS.items():
            for kw in keywords:
                if kw in user_input:
                    return metric
        return None
    
    @classmethod
    def _extract_time_from_input(cls, user_input: str) -> Optional[str]:
        """从输入中提取时间关键词"""
        time_patterns = [
            (r'一周', '一周'),
            (r'一个月', '一个月'),
            (r'一年', '一年'),
            (r'最近(\d+)天', '最近{0}天'),
            (r'最近(\d+)周', '最近{0}周'),
            (r'最近(\d+)月', '最近{0}月'),
            (r'最近(\d+)年', '最近{0}年'),
        ]
        
        for pattern, template in time_patterns:
            match = re.search(pattern, user_input)
            if match:
                if '{0}' in template:
                    return template.format(match.group(1))
                return template
        
        for time_kw in cls.TIME_KEYWORDS:
            if time_kw in user_input:
                return time_kw
        
        return None
    
    @classmethod
    def _extract_table_entity_from_input(cls, user_input: str) -> Optional[str]:
        """从输入中提取表实体关键词"""
        for entity, keywords in cls.TABLE_ENTITY_KEYWORDS.items():
            for kw in keywords:
                if kw in user_input:
                    return entity
        return None
    
    @classmethod
    def _extract_entity_from_input(cls, user_input: str) -> Optional[str]:
        """从输入中提取实体词（地区、时间等）"""
        for region in cls.REGION_KEYWORDS:
            if region in user_input:
                return f"region={region}"
        
        for time_kw in cls.TIME_KEYWORDS:
            if time_kw in user_input:
                return f"time={time_kw}"
        
        add_pattern = re.compile(r'(?:加上|再加上|还有)\s*(.+)')
        match = add_pattern.search(user_input)
        if match:
            return match.group(1).strip()
        
        return None
    
    @classmethod
    def _build_base_context(cls, last_question: str, last_conditions: Dict[str, str],
                            last_tables: List[str] = None,
                            exclude_metric: bool = False,
                            exclude_time: bool = False) -> str:
        """
        构建基础上下文
        重要：包含表名信息，确保追问时能正确选择表
        """
        parts = []
        
        if last_tables:
            table = last_tables[0] if isinstance(last_tables, list) else last_tables
            table_entity = cls._map_table_to_entity(table)
            if table_entity:
                parts.append(table_entity)
        
        for region in cls.REGION_KEYWORDS:
            if region in last_question:
                parts.append(region)
                break
        
        if not exclude_time:
            for time_kw in cls.TIME_KEYWORDS:
                if time_kw in last_question:
                    parts.append(time_kw)
                    break
        
        if not exclude_metric:
            for metric, keywords in cls.METRIC_KEYWORDS.items():
                for kw in keywords:
                    if kw in last_question:
                        parts.append(metric)
                        break
        
        if last_conditions:
            for key, value in last_conditions.items():
                if key.lower() not in ['id', 'created_at', 'updated_at', 'create_time']:
                    if value not in ''.join(parts):
                        parts.append(value)
        
        return ''.join(parts) if parts else last_question
    
    @classmethod
    def _map_table_to_entity(cls, table_name: str) -> Optional[str]:
        """将表名映射为业务实体名称"""
        table_lower = table_name.lower()
        
        table_mapping = {
            'order': '订单',
            'orders': '订单',
            'user': '用户',
            'users': '用户',
            'product': '商品',
            'products': '商品',
            'sale': '销售',
            'sales': '销售',
            'stock': '库存',
            'inventory': '库存',
            'customer': '客户',
            'customers': '客户',
        }
        
        for key, entity in table_mapping.items():
            if key in table_lower:
                return entity
        
        for entity, keywords in cls.TABLE_ENTITY_KEYWORDS.items():
            for kw in keywords:
                if kw in table_lower:
                    return entity
        
        return None


class ContextProcessor:
    """上下文处理器，整合所有功能"""
    
    @classmethod
    async def process_user_input_async(cls, user_input: str, session, settings=None) -> Tuple[str, str]:
        """
        处理用户输入（异步版本，使用 LLM 增强改写）
        返回 (处理后的完整问题, 紧凑上下文)
        """
        if FollowUpDetector.is_follow_up(user_input, session):
            full_question = await QuestionRewriter.rewrite_with_llm(user_input, session, settings)
        else:
            full_question = user_input
        
        compact_context = session.get_compact_context()
        
        return full_question, compact_context
    
    @classmethod
    def process_user_input(cls, user_input: str, session) -> Tuple[str, str]:
        """
        处理用户输入（同步版本，使用规则改写）
        返回 (处理后的完整问题, 紧凑上下文)
        """
        if FollowUpDetector.is_follow_up(user_input, session):
            full_question = QuestionRewriter.rewrite(user_input, session)
        else:
            full_question = user_input
        
        compact_context = session.get_compact_context()
        
        return full_question, compact_context
    
    @classmethod
    def update_session_context(cls, session, sql: str, question: str, result_summary: str = ""):
        """
        更新会话上下文
        """
        parsed = SQLParser.parse(sql)
        
        session.context['last_sql'] = sql
        session.context['last_question'] = question
        session.context['last_tables'] = parsed.tables
        session.context['last_conditions'] = parsed.conditions
        session.context['last_metric'] = parsed.metric
        session.context['last_result_summary'] = result_summary
        
        action_type = cls._detect_action_type(question, sql)
        session.context['last_action_type'] = action_type
    
    @classmethod
    def _detect_action_type(cls, question: str, sql: str) -> str:
        """检测查询类型"""
        action_keywords = {
            '购买': ['买', '购买', '下单', '订单'],
            '销售': ['卖', '销售', '出售'],
            '统计': ['统计', '数量', '多少', '总计'],
            '查询': ['查询', '查找', '搜索', '显示'],
            '分析': ['分析', '趋势', '对比', '比较'],
        }
        
        for action, keywords in action_keywords.items():
            for kw in keywords:
                if kw in question:
                    return action
        
        sql_upper = sql.upper()
        if 'COUNT' in sql_upper or 'SUM' in sql_upper:
            return '统计'
        if 'AVG' in sql_upper:
            return '分析'
        
        return '查询'
