from typing import Dict, Optional
from loguru import logger

from NeurSQL.config.settings import Settings
from NeurSQL.core.rag.client import LightRAGClient
from NeurSQL.core.skills.base import BaseSkill, SkillContext, SkillResult, SkillType
from NeurSQL.core.skills.intent_classifier import IntentClassifier
from NeurSQL.core.skills.chat_skill import ChatSkill
from NeurSQL.core.skills.sql_query_skill import SQLQuerySkill
from NeurSQL.core.skills.multi_step_skill import MultiStepSkill
from NeurSQL.core.skills.analytics_skill import AnalyticsSkill
from NeurSQL.core.session.session_manager import SessionManager, Message
from NeurSQL.core.session.context_processor import ContextProcessor, FollowUpDetector


class SkillRouter:
    def __init__(
        self, 
        settings: Settings, 
        rag_client: Optional[LightRAGClient] = None,
        session_manager: Optional[SessionManager] = None,
        max_steps: int = 5,
        max_parallel: int = 3,
        analytics_sensitivity: float = 2.0,
        analytics_prediction_periods: int = 3
    ):
        self.settings = settings
        self.rag_client = rag_client
        self.session_manager = session_manager or SessionManager()
        self.intent_classifier = IntentClassifier(settings)
        self.max_steps = max_steps
        self.max_parallel = max_parallel
        self.analytics_sensitivity = analytics_sensitivity
        self.analytics_prediction_periods = analytics_prediction_periods
        self._skills: Dict[SkillType, BaseSkill] = {}
        self._register_skills()
    
    def _register_skills(self):
        self._skills[SkillType.CHAT] = ChatSkill(self.settings)
        self._skills[SkillType.SQL_QUERY] = SQLQuerySkill(self.settings, self.rag_client)
        self._skills[SkillType.MULTI_STEP_QUERY] = MultiStepSkill(
            self.settings, 
            self.rag_client,
            max_steps=self.max_steps,
            max_parallel=self.max_parallel
        )
        self._skills[SkillType.DATA_ANALYTICS] = AnalyticsSkill(
            self.settings,
            self.rag_client,
            sensitivity=self.analytics_sensitivity,
            prediction_periods=self.analytics_prediction_periods
        )
        logger.info(f"[SkillRouter] 已注册 {len(self._skills)} 个 Skill: {list(self._skills.keys())}")
    
    async def route(self, context: SkillContext) -> SkillResult:
        session = self.session_manager.get_session(context.session_id) if context.session_id else None
        
        if session:
            if FollowUpDetector.is_follow_up(context.user_input, session):
                full_question, compact_context = ContextProcessor.process_user_input(
                    context.user_input, session
                )
                context.user_input = full_question
                context.compact_context = compact_context
                logger.info(f"[SkillRouter] 问题改写: '{context.original_input}' -> '{context.user_input}'")
                logger.info(f"[SkillRouter] 紧凑上下文: '{compact_context}'")
            else:
                context.compact_context = session.get_compact_context()
        
        intent = await self.intent_classifier.classify(context.user_input, context.compact_context or "")
        logger.info(f"[SkillRouter] 意图: {intent.value}")
        
        if session:
            self.session_manager.update_context(
                context.session_id, 
                "last_intent", 
                intent.value
            )
        
        skill = self._skills.get(intent)
        
        if skill is None:
            logger.warning(f"[SkillRouter] 未找到对应的 Skill: {intent}")
            return SkillResult(
                success=False,
                skill_type=SkillType.UNKNOWN,
                response="抱歉，我无法处理这种类型的请求。",
                error="UNKNOWN_INTENT"
            )
        
        logger.info(f"[SkillRouter] 执行 Skill: {skill.name}")
        result = await skill.execute(context)
        
        if session and context.session_id:
            self._save_to_session(context.session_id, context, result)
        
        return result
    
    def _save_to_session(self, session_id: str, context: SkillContext, result: SkillResult):
        user_msg = Message(role="user", content=context.original_input)
        self.session_manager.add_message(session_id, user_msg)
        
        assistant_msg = Message(
            role="assistant",
            content=result.response,
            sql=result.data.get("sql") if result.data else None,
            result_summary=f"成功: {result.success}"
        )
        self.session_manager.add_message(session_id, assistant_msg)
        
        if result.success and result.data and result.data.get("sql"):
            session = self.session_manager.get_session(session_id)
            if session:
                ContextProcessor.update_session_context(
                    session,
                    sql=result.data["sql"],
                    question=context.original_input,
                    result_summary=result.data.get("result_summary", "")
                )
    
    def create_session(self) -> str:
        session = self.session_manager.create_session()
        logger.info(f"[SkillRouter] 创建新会话: {session.session_id}")
        return session.session_id
    
    def get_skill(self, skill_type: SkillType) -> Optional[BaseSkill]:
        return self._skills.get(skill_type)
    
    def register_skill(self, skill: BaseSkill):
        self._skills[skill.skill_type] = skill
        logger.info(f"[SkillRouter] 注册了 Skill: {skill.name}")
