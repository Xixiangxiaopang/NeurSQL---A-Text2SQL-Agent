from dataclasses import dataclass, field
from typing import Optional, List, Any, TYPE_CHECKING
from enum import Enum
from loguru import logger

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from NeurSQL.config.settings import Settings
from NeurSQL.core.skills.base import SkillContext, SkillResult, SkillType
from NeurSQL.core.agent.prompts import (
    REACT_SYSTEM_PROMPT,
    REACT_THINK_PROMPT,
    REACT_ERROR_PROMPT,
    REACT_SUCCESS_PROMPT
)

if TYPE_CHECKING:
    from NeurSQL.core.agent.action_executor import ActionExecutor


class ActionType(Enum):
    GENERATE_SQL = "generate_sql"
    FIX_SQL = "fix_sql"
    EXECUTE_SQL = "execute_sql"
    EXPLAIN_RESULT = "explain_result"
    FINISH = "finish"
    ASK_USER = "ask_user"


@dataclass
class Thought:
    content: str
    action: ActionType
    action_input: str


@dataclass
class Observation:
    action: ActionType
    result: str
    success: bool
    error: Optional[str] = None
    data: Optional[Any] = None


@dataclass
class ReActContext:
    original_question: str
    thoughts: List[Thought] = field(default_factory=list)
    observations: List[Observation] = field(default_factory=list)
    current_sql: Optional[str] = None
    current_result: Optional[Any] = None
    iteration: int = 0


class ReActAgent:
    MAX_ITERATIONS: int = 5
    
    def __init__(self, settings: Settings, max_iterations: int = 5):
        self.settings = settings
        self.max_iterations = max_iterations
        self._llm: Optional[ChatOpenAI] = None
        self._action_executor: Optional['ActionExecutor'] = None
    
    @property
    def llm(self) -> ChatOpenAI:
        if self._llm is None:
            if not self.settings.openai_api_key:
                raise ValueError("API 密钥未配置")
            self._llm = ChatOpenAI(
                model=self.settings.llm_model,
                openai_api_key=self.settings.openai_api_key,
                openai_api_base=self.settings.openai_api_base,
                temperature=0.1,
                request_timeout=60
            )
        return self._llm
    
    @property
    def action_executor(self) -> 'ActionExecutor':
        if self._action_executor is None:
            from NeurSQL.core.agent.action_executor import ActionExecutor
            self._action_executor = ActionExecutor(self.settings)
        return self._action_executor
    
    async def execute(self, question: str, skill_context: SkillContext) -> SkillResult:
        context = ReActContext(original_question=question)
        
        while context.iteration < self.max_iterations:
            context.iteration += 1
            logger.info(f"[ReActAgent] 开始第 {context.iteration} 轮迭代")
            
            thought = await self._think(context)
            context.thoughts.append(thought)
            logger.info(f"[ReActAgent] 思考: {thought.content}, 行动: {thought.action.value}")
            
            if thought.action == ActionType.FINISH:
                logger.info("[ReActAgent] 任务完成")
                return self._build_result(context, success=True)
            
            observation = await self.action_executor.execute(
                thought.action, 
                thought.action_input,
                skill_context,
                context
            )
            context.observations.append(observation)
            logger.info(f"[ReActAgent] 观察: success={observation.success}, result={observation.result[:100] if observation.result else 'None'}...")
            
            if observation.success and thought.action == ActionType.GENERATE_SQL:
                context.current_sql = observation.data
            
            if observation.success and thought.action == ActionType.EXECUTE_SQL:
                context.current_result = observation.data
                return self._build_result(context, success=True)
            
            if observation.success and thought.action == ActionType.EXPLAIN_RESULT:
                return self._build_result(context, success=True, explanation=observation.data)
        
        logger.warning(f"[ReActAgent] 达到最大迭代次数 {self.max_iterations}")
        return self._build_result(context, success=False, error="达到最大迭代次数")
    
    async def _think(self, context: ReActContext) -> Thought:
        prompt = self._build_think_prompt(context)
        
        try:
            response = await self.llm.ainvoke([
                SystemMessage(content=REACT_SYSTEM_PROMPT),
                HumanMessage(content=prompt)
            ])
            return self._parse_thought(response.content)
        except Exception as e:
            logger.error(f"[ReActAgent] 思考过程出错: {e}")
            return Thought(
                content=f"思考过程出错: {str(e)}",
                action=ActionType.FINISH,
                action_input=""
            )
    
    def _build_think_prompt(self, context: ReActContext) -> str:
        history = self._format_history(context)
        current_sql = context.current_sql or "未生成"
        current_result_summary = self._get_result_summary(context)
        
        return REACT_THINK_PROMPT.format(
            question=context.original_question,
            iteration=context.iteration,
            current_sql=current_sql,
            current_result_summary=current_result_summary,
            history=history
        )
    
    def _format_history(self, context: ReActContext) -> str:
        if not context.thoughts:
            return "暂无历史记录"
        
        lines = []
        for i, thought in enumerate(context.thoughts):
            lines.append(f"第 {i+1} 轮:")
            lines.append(f"  思考: {thought.content}")
            lines.append(f"  行动: {thought.action.value}")
            
            if i < len(context.observations):
                obs = context.observations[i]
                result_preview = obs.result[:200] if obs.result and len(obs.result) > 200 else obs.result
                lines.append(f"  观察: {result_preview}")
        
        return "\n".join(lines)
    
    def _get_result_summary(self, context: ReActContext) -> str:
        if not context.current_result:
            return "无结果"
        
        if isinstance(context.current_result, dict):
            rows = context.current_result.get("rows", [])
            return f"共 {len(rows)} 条记录"
        
        return str(context.current_result)[:100]
    
    def _parse_thought(self, response: str) -> Thought:
        lines = response.strip().split("\n")
        content = ""
        action = ActionType.FINISH
        action_input = ""
        
        for line in lines:
            line = line.strip()
            if line.startswith("思考:") or line.startswith("Thought:"):
                content = line.split(":", 1)[1].strip()
            elif line.startswith("行动:") or line.startswith("Action:"):
                action_str = line.split(":", 1)[1].strip().upper()
                action_map = {
                    "GENERATE_SQL": ActionType.GENERATE_SQL,
                    "FIX_SQL": ActionType.FIX_SQL,
                    "EXECUTE_SQL": ActionType.EXECUTE_SQL,
                    "EXPLAIN_RESULT": ActionType.EXPLAIN_RESULT,
                    "FINISH": ActionType.FINISH,
                    "ASK_USER": ActionType.ASK_USER
                }
                action = action_map.get(action_str, ActionType.FINISH)
            elif line.startswith("输入:") or line.startswith("Input:"):
                action_input = line.split(":", 1)[1].strip()
        
        if not content:
            content = response[:200]
        
        return Thought(content=content, action=action, action_input=action_input)
    
    def _build_result(
        self, 
        context: ReActContext, 
        success: bool, 
        error: Optional[str] = None,
        explanation: Optional[str] = None
    ) -> SkillResult:
        response = explanation or ""
        
        if context.observations:
            last_obs = context.observations[-1]
            if last_obs.action == ActionType.EXPLAIN_RESULT and last_obs.data:
                response = last_obs.data
            elif last_obs.action == ActionType.EXECUTE_SQL and last_obs.success:
                response = last_obs.result
        
        if not response and success:
            response = "查询完成。"
        elif not response and not success:
            response = error or "查询失败。"
        
        return SkillResult(
            success=success,
            skill_type=SkillType.SQL_QUERY,
            response=response,
            data={
                "sql": context.current_sql,
                "result": context.current_result,
                "iterations": context.iteration,
                "thoughts": [
                    {
                        "content": t.content, 
                        "action": t.action.value,
                        "action_input": t.action_input
                    } for t in context.thoughts
                ],
                "observations": [
                    {
                        "action": o.action.value,
                        "success": o.success,
                        "result": o.result[:500] if o.result else None
                    } for o in context.observations
                ]
            },
            error=error
        )
