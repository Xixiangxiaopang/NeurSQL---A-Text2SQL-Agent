from typing import Optional
from loguru import logger
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from NeurSQL.config.settings import Settings
from NeurSQL.core.skills.base import SkillType


INTENT_CLASSIFICATION_PROMPT = """你是一个意图分类器。请根据上下文状态和当前用户输入，判断用户的意图。

## 上下文状态
{context}

## 当前用户输入
{user_input}

## 意图类型说明

1. **sql_query** - 简单的数据库查询
   - 单表查询或简单关联查询
   - 统计、计数、求和等聚合操作
   - 追问、补充说明（如"买的呢"、"那另一个呢"、"最近一年的"）
   - 任何与数据、记录、数量相关的问题

2. **multi_step_query** - 复杂多步查询
   - 需要先计算某值再筛选（如"比平均销售额高的"）
   - 包含多个依赖步骤（如"找出销售额最高的用户，然后查他的订单"）
   - 需要对比分析（如"对比本月和上月"）

3. **data_analytics** - 数据分析
   - 明确要求分析数据、生成报告
   - 需要趋势分析、异常检测
   - 需要洞察和建议

4. **chat** - 闲聊
   - 打招呼、问候
   - 询问你的能力、功能
   - 与数据库完全无关的问题

## 判断要点

1. **有上下文状态时**：
   - 如果用户是在追问或补充之前的问题，应判断为 sql_query
   - 结合上下文状态理解用户的真实意图

2. **无上下文状态时**：
   - 根据用户输入的内容直接判断

3. **默认倾向**：
   - 如果不确定，优先选择 sql_query
   - 只有明确是闲聊才选择 chat

请只返回意图名称（sql_query、multi_step_query、data_analytics 或 chat），不要返回其他内容。"""


class IntentClassifier:
    def __init__(self, settings: Settings):
        self.settings = settings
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
                temperature=0.1
            )
        return self._llm
    
    async def classify(self, user_input: str, compact_context: str = "") -> SkillType:
        prompt = INTENT_CLASSIFICATION_PROMPT.format(
            user_input=user_input,
            context=compact_context if compact_context else "（无上下文，这是对话的开始）"
        )
        
        try:
            response = self.llm.invoke([
                SystemMessage(content="你是一个意图分类器，只返回意图名称，不要返回其他内容。"),
                HumanMessage(content=prompt)
            ])
            
            intent_str = response.content.strip().lower()
            logger.info(f"[意图分类] 用户输入: {user_input[:50]}... -> {intent_str}")
            
            if "sql_query" in intent_str or "sql" in intent_str:
                return SkillType.SQL_QUERY
            elif "multi_step" in intent_str:
                return SkillType.MULTI_STEP_QUERY
            elif "analytics" in intent_str or "analysis" in intent_str:
                return SkillType.DATA_ANALYTICS
            elif "chat" in intent_str:
                return SkillType.CHAT
            else:
                logger.warning(f"[意图分类] 未知意图: {intent_str}，默认为 SQL 查询")
                return SkillType.SQL_QUERY
                
        except Exception as e:
            logger.error(f"[意图分类] 分类失败: {e}")
            if compact_context:
                return SkillType.SQL_QUERY
            return SkillType.CHAT
