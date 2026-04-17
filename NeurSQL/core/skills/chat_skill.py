from typing import Optional
from loguru import logger
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from NeurSQL.config.settings import Settings
from NeurSQL.core.skills.base import BaseSkill, SkillContext, SkillResult, SkillType


CHAT_SYSTEM_PROMPT = """你是一个友好的 AI 助手，名叫 NeurSQL。你的主要功能是帮助用户查询数据库。

当用户与你闲聊时，请：
1. 友好地回应
2. 如果用户询问你的功能，告诉他们你可以帮助查询数据库
3. 保持简洁，不要过于冗长

你的核心能力：
- 将自然语言转换为 SQL 查询
- 支持多种数据库（MySQL、PostgreSQL、SQLite 等）
- 使用 RAG 技术增强查询理解"""


class ChatSkill(BaseSkill):
    def __init__(self, settings: Settings):
        self.settings = settings
        self._llm: Optional[ChatOpenAI] = None
    
    @property
    def name(self) -> str:
        return "chat"
    
    @property
    def skill_type(self) -> SkillType:
        return SkillType.CHAT
    
    @property
    def description(self) -> str:
        return "处理用户的闲聊和一般性问题"
    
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
                temperature=0.7
            )
        return self._llm
    
    async def execute(self, context: SkillContext) -> SkillResult:
        try:
            response = self.llm.invoke([
                SystemMessage(content=CHAT_SYSTEM_PROMPT),
                HumanMessage(content=context.user_input)
            ])
            
            reply = response.content.strip()
            logger.info(f"[ChatSkill] 回复: {reply[:100]}...")
            
            return SkillResult(
                success=True,
                skill_type=SkillType.CHAT,
                response=reply
            )
            
        except Exception as e:
            logger.error(f"[ChatSkill] 执行失败: {e}")
            return SkillResult(
                success=False,
                skill_type=SkillType.CHAT,
                response="抱歉，我遇到了一些问题，请稍后再试。",
                error=str(e)
            )
