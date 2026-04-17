from typing import Optional
from loguru import logger
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from NeurSQL.config.settings import Settings
from NeurSQL.core.session.session_manager import Session


QUESTION_REWRITE_PROMPT = """你是一个问题改写助手。你的任务是根据历史对话，将用户的当前问题改写为完整、独立的问题。

## 历史对话
{history}

## 上一次查询信息
{last_query_info}

## 当前问题
{question}

## 改写规则
1. 如果用户想要修改上一次查询的条件（如时间范围、数量限制等），生成一个完整的新查询问题
2. 如果用户使用了代词（如"那"、"这个"、"那个"），替换为具体的表名或字段名
3. 如果用户的问题依赖上下文（如"前三个"、"刚才的"），补充完整信息
4. 如果用户的问题本身是完整的，直接返回原问题
5. 只返回改写后的问题，不要添加任何解释

## 示例
历史: 用户问"查找最近卖的最好的商品" -> 返回了最近一个月的销售数据
当前: "可以查找最近一年的吗"
改写: "查找最近一年卖的最好的商品"

历史: 用户问"查询用户表" -> 返回了所有用户
当前: "只要前10条"
改写: "查询用户表的前10条记录"

## 改写后的问题
"""


class QuestionRewriter:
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
    
    def _extract_last_query_info(self, session: Session) -> str:
        parts = []
        
        if session.context.get("last_sql"):
            parts.append(f"上一次SQL: {session.context['last_sql']}")
        
        if session.context.get("last_result_summary"):
            parts.append(f"上一次结果: {session.context['last_result_summary']}")
        
        if session.context.get("last_question"):
            parts.append(f"上一次问题: {session.context['last_question']}")
        
        return "\n".join(parts) if parts else "无上一次查询信息"
    
    def _extract_context_from_session(self, session: Session) -> str:
        context_parts = []
        
        if session.context.get("mentioned_tables"):
            tables = session.context["mentioned_tables"]
            if tables:
                context_parts.append(f"讨论过的表: {', '.join(tables)}")
        
        history = session.get_context_string(n=3)
        if history:
            context_parts.append(f"对话历史:\n{history}")
        
        return "\n".join(context_parts) if context_parts else "暂无历史对话"
    
    async def rewrite(self, question: str, session: Optional[Session] = None) -> str:
        if session is None or len(session.messages) == 0:
            logger.info(f"[QuestionRewriter] 无历史对话，返回原问题")
            return question
        
        history = self._extract_context_from_session(session)
        last_query_info = self._extract_last_query_info(session)
        
        prompt = QUESTION_REWRITE_PROMPT.format(
            history=history,
            last_query_info=last_query_info,
            question=question
        )
        
        try:
            response = self.llm.invoke([
                SystemMessage(content="你是一个问题改写助手，只返回改写后的问题，不要添加任何解释。"),
                HumanMessage(content=prompt)
            ])
            
            rewritten = response.content.strip()
            
            if rewritten.lower() == question.lower():
                logger.info(f"[QuestionRewriter] 问题无需改写")
            else:
                logger.info(f"[QuestionRewriter] 问题改写: '{question}' -> '{rewritten}'")
            
            return rewritten
            
        except Exception as e:
            logger.error(f"[QuestionRewriter] 改写失败: {e}")
            return question
    
    def is_follow_up_question(self, question: str, session: Optional[Session] = None) -> bool:
        if session is None or len(session.messages) == 0:
            return False
        
        if len(question.strip()) <= 15:
            return True
        
        follow_up_indicators = [
            "那", "呢", "吧", "这个", "那个", "刚才", "之前",
            "吗", "啊", "呀", "继续", "然后", "接着",
            "可以", "能", "能不能", "只要", "只看", "换成", "改成",
            "换成吗", "变成", "换成吧", "要是"
        ]
        
        question_lower = question.lower()
        return any(indicator in question_lower for indicator in follow_up_indicators)
