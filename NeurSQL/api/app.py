from fastapi import FastAPI, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from typing import Optional, AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from datetime import datetime
from decimal import Decimal
import json
import time
import asyncio
from .models import (
    QueryRequest, QueryResponse, ConfigResponse, ConfigUpdateRequest,
    CorrectionHistoryResponse, CorrectionStatisticsResponse, CorrectionRecord,
    ThinkingStep, StreamEvent
)
from .dependencies import (
    get_db_manager, get_rag_client, get_settings, 
    reset_settings, reset_clients, initialize_rag, 
    switch_database, reindex_schema, get_skill_router,
    get_session_manager
)
from NeurSQL.core.database_manager import DatabaseManager
from NeurSQL.core.rag.client import LightRAGClient
from NeurSQL.core.skills.skill_router import SkillRouter
from NeurSQL.core.skills.base import SkillContext, SkillType
from NeurSQL.core.skills.intent_classifier import IntentClassifier
from NeurSQL.core.skills.sql_query_skill import SQLQuerySkill
from NeurSQL.core.session.session_manager import SessionManager, Message
from NeurSQL.core.session.context_processor import ContextProcessor, FollowUpDetector
from NeurSQL.config.settings import Settings
from loguru import logger


FRONTEND_DIR = Path(__file__).parent.parent.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("正在启动服务...")
    await initialize_rag()
    yield
    logger.info("服务已停止")


app = FastAPI(
    title="NeurSQL API",
    description="自然语言 SQL 查询代理 API - Skill 架构 + 会话上下文 + SQL 自动修正",
    version="0.4.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/", response_class=HTMLResponse)
async def root():
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return HTMLResponse(content="<h1>Frontend not found</h1>", status_code=404)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/databases")
async def list_databases(db_manager: DatabaseManager = Depends(get_db_manager)):
    databases = db_manager.list()
    return [
        {"name": name, "url": url}
        for name, url in databases
    ]


@app.post("/databases/switch")
async def switch_db(
    db_name: str,
    db_manager: DatabaseManager = Depends(get_db_manager)
):
    databases = dict(db_manager.list())
    if db_name not in databases:
        return {"success": False, "error": f"数据库 '{db_name}' 不存在"}
    
    db_url = databases[db_name]
    db_manager.use(db_name)
    
    success = await switch_database(db_url, db_name)
    
    return {"success": success, "current_db": db_name}


@app.post("/query", response_model=QueryResponse)
async def query(
    request: QueryRequest,
    db_manager: DatabaseManager = Depends(get_db_manager),
    skill_router: Optional[SkillRouter] = Depends(get_skill_router),
    session_manager: SessionManager = Depends(get_session_manager)
):
    try:
        if request.db_name:
            databases = dict(db_manager.list())
            if request.db_name not in databases:
                return QueryResponse(
                    success=False,
                    error=f"数据库 '{request.db_name}' 不存在",
                    error_code="DATABASE_NOT_FOUND"
                )
            db_url = databases[request.db_name]
        else:
            db_url = db_manager.current_db()
        
        if skill_router is None:
            return QueryResponse(
                success=False,
                error="Skill 路由器未初始化",
                error_code="SKILL_ROUTER_NOT_INITIALIZED"
            )
        
        sql_skill = skill_router.get_skill(skill_router._skills.get(
            __import__('NeurSQL.core.skills.base', fromlist=['SkillType']).SkillType.SQL_QUERY
        ).skill_type) if skill_router._skills else None
        
        if sql_skill and hasattr(sql_skill, 'auto_fix'):
            sql_skill.auto_fix = request.auto_fix if request.auto_fix is not None else True
        if sql_skill and hasattr(sql_skill, 'max_retries'):
            sql_skill.max_retries = request.max_retries if request.max_retries is not None else 3
        
        session = session_manager.get_or_create_session(request.session_id)
        
        user_msg = Message(role="user", content=request.question)
        session_manager.add_message(session.session_id, user_msg)
        
        context = SkillContext(
            user_input=request.question,
            db_url=db_url,
            db_name=request.db_name,
            use_rag=request.use_rag if request.use_rag is not None else True,
            session_id=session.session_id,
            history=session.get_context_string(n=5)
        )
        
        result = await skill_router.route(context)
        
        assistant_msg = Message(
            role="assistant",
            content=result.response,
            sql=result.data.get("sql") if result.data else None,
            result_summary=f"成功: {result.success}"
        )
        session_manager.add_message(session.session_id, assistant_msg)
        
        if result.success and result.data:
            sql = result.data.get("sql")
            if sql:
                session_manager.update_context(
                    session.session_id,
                    "last_sql",
                    sql
                )
                tables = _extract_tables_from_sql(sql)
                if tables:
                    session_manager.update_context(
                        session.session_id,
                        "last_tables",
                        tables
                    )
            session_manager.update_context(
                session.session_id,
                "last_question",
                request.question
            )
            action_type = _extract_action_type(request.question, sql)
            session_manager.update_context(
                session.session_id,
                "last_action_type",
                action_type
            )
            if result.data.get("result"):
                row_count = len(result.data["result"].get("rows", []))
                session_manager.update_context(
                    session.session_id,
                    "last_result_summary",
                    f"返回了 {row_count} 条记录"
                )
        
        rewritten = None
        if context.user_input != context.original_input:
            rewritten = context.user_input
        
        corrections = None
        if result.data and result.data.get("corrections"):
            from .models import CorrectionAttempt
            corrections = [
                CorrectionAttempt(**c) for c in result.data["corrections"]
            ]
        
        execution_plan = None
        if result.data and result.data.get("plan_id"):
            from .models import ExecutionPlanResponse, ExecutionStepSummary
            step_summaries = [
                ExecutionStepSummary(**s) 
                for s in result.data.get("step_summaries", [])
            ]
            execution_plan = ExecutionPlanResponse(
                plan_id=result.data["plan_id"],
                complexity=result.data.get("complexity", "unknown"),
                step_count=result.data.get("step_count", 0),
                step_summaries=step_summaries,
                total_time_ms=result.data.get("total_time_ms", 0)
            )
        
        response = QueryResponse(
            success=result.success,
            sql=result.data.get("sql") if result.data else None,
            result=result.data.get("result") if result.data else None,
            explanation=result.response if result.success else None,
            error=result.error if not result.success else None,
            error_code=result.error if not result.success else None,
            session_id=session.session_id,
            rewritten_question=rewritten,
            corrections=corrections,
            execution_plan=execution_plan,
            skill_type=result.skill_type.value if result.skill_type else None
        )
        
        if not result.success and result.skill_type.value == "chat":
            response = QueryResponse(
                success=True,
                explanation=result.response,
                session_id=session.session_id
            )
        
        return response
        
    except Exception as e:
        logger.exception("查询处理异常")
        return QueryResponse(
            success=False,
            error=f"内部服务器错误: {str(e)}",
            error_code="INTERNAL_ERROR"
        )


def _extract_tables_from_sql(sql: str) -> list:
    import re
    if not sql:
        return []
    
    tables = []
    
    from_pattern = r'\bFROM\s+([a-zA-Z_][a-zA-Z0-9_]*)'
    join_pattern = r'\bJOIN\s+([a-zA-Z_][a-zA-Z0-9_]*)'
    into_pattern = r'\bINTO\s+([a-zA-Z_][a-zA-Z0-9_]*)'
    update_pattern = r'\bUPDATE\s+([a-zA-Z_][a-zA-Z0-9_]*)'
    
    tables.extend(re.findall(from_pattern, sql, re.IGNORECASE))
    tables.extend(re.findall(join_pattern, sql, re.IGNORECASE))
    tables.extend(re.findall(into_pattern, sql, re.IGNORECASE))
    tables.extend(re.findall(update_pattern, sql, re.IGNORECASE))
    
    return list(set(tables))


def _extract_action_type(question: str, sql: str) -> str:
    question_lower = question.lower()
    sql_lower = sql.lower() if sql else ""
    
    if "买" in question_lower or "购买" in question_lower:
        return "购买查询"
    elif "卖" in question_lower or "销售" in question_lower:
        return "销售查询"
    elif "订单" in question_lower:
        return "订单查询"
    elif "用户" in question_lower:
        return "用户查询"
    elif "统计" in question_lower or "count" in sql_lower or "sum" in sql_lower:
        return "统计查询"
    elif "avg" in sql_lower or "平均" in question_lower:
        return "平均值查询"
    else:
        return "数据查询"


def _json_serializer(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    elif isinstance(obj, datetime):
        return obj.isoformat()
    elif isinstance(obj, bytes):
        return obj.decode('utf-8', errors='replace')
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _send_event(event: str, data: dict) -> str:
    return f"data: {json.dumps({'event': event, 'data': data}, ensure_ascii=False, default=_json_serializer)}\n\n"


async def stream_query_generator(
    request: QueryRequest,
    db_manager: DatabaseManager,
    skill_router: Optional[SkillRouter],
    session_manager: SessionManager
) -> AsyncGenerator[str, None]:
    thinking_steps = []
    
    try:
        if request.db_name:
            databases = dict(db_manager.list())
            if request.db_name not in databases:
                yield _send_event("error", {"message": f"数据库 '{request.db_name}' 不存在"})
                return
            db_url = databases[request.db_name]
        else:
            db_url = db_manager.current_db()
        
        if skill_router is None:
            yield _send_event("error", {"message": "Skill 路由器未初始化"})
            return
        
        session = session_manager.get_or_create_session(request.session_id)
        
        yield _send_event("thinking", {
            "step": "init",
            "status": "start",
            "message": "正在初始化查询..."
        })
        thinking_steps.append({"step": "init", "message": "初始化查询"})
        
        user_msg = Message(role="user", content=request.question)
        session_manager.add_message(session.session_id, user_msg)
        
        context = SkillContext(
            user_input=request.question,
            db_url=db_url,
            db_name=request.db_name,
            use_rag=request.use_rag if request.use_rag is not None else True,
            session_id=session.session_id
        )
        
        if FollowUpDetector.is_follow_up(context.user_input, session):
            yield _send_event("thinking", {
                "step": "rewrite",
                "status": "start",
                "message": "正在理解追问..."
            })
            thinking_steps.append({"step": "rewrite", "message": "理解追问"})
            
            try:
                settings = Settings()
                full_question, compact_context = await ContextProcessor.process_user_input_async(
                    context.user_input, session, settings
                )
                
                original_question = context.user_input
                context.user_input = full_question
                context.compact_context = compact_context
                
                yield _send_event("thinking", {
                    "step": "rewrite",
                    "status": "done",
                    "message": f"问题改写: '{request.question}' -> '{full_question}'",
                    "detail": f"原问题: {original_question}\n改写后: {full_question}"
                })
                logger.info(f"[StreamQuery] 问题改写: '{request.question}' -> '{full_question}'")
                logger.info(f"[StreamQuery] 紧凑上下文: '{compact_context}'")
                
            except Exception as e:
                context.compact_context = session.get_compact_context()
                yield _send_event("thinking", {
                    "step": "rewrite",
                    "status": "warning",
                    "message": f"问题改写失败: {str(e)}"
                })
        else:
            if FollowUpDetector.needs_context(context.user_input, session):
                context.compact_context = session.get_compact_context()
            else:
                context.compact_context = ""
        
        yield _send_event("thinking", {
            "step": "classify",
            "status": "start",
            "message": "正在分析问题意图..."
        })
        thinking_steps.append({"step": "classify", "message": "分析问题意图"})
        
        settings = Settings()
        intent_classifier = IntentClassifier(settings)
        
        try:
            intent = await intent_classifier.classify(context.user_input, context.compact_context)
            yield _send_event("thinking", {
                "step": "classify",
                "status": "done",
                "message": f"意图识别完成: {intent.value}"
            })
            logger.info(f"[StreamQuery] 意图分类结果: {intent.value}")
        except Exception as e:
            yield _send_event("thinking", {
                "step": "classify",
                "status": "warning",
                "message": f"意图分类失败，默认为 SQL 查询: {str(e)}"
            })
            intent = SkillType.SQL_QUERY
        
        if intent == SkillType.CHAT:
            async for event in _stream_chat_response(context, skill_router, session_manager, session.session_id):
                yield event
            return
        
        if intent == SkillType.MULTI_STEP_QUERY:
            async for event in _stream_multi_step_response(context, skill_router, session_manager, session.session_id):
                yield event
            return
        
        if intent == SkillType.DATA_ANALYTICS:
            async for event in _stream_analytics_response(context, skill_router, session_manager, session.session_id):
                yield event
            return
        
        async for event in _stream_sql_response(
            context, skill_router, session_manager, session.session_id,
            settings, request.max_retries, thinking_steps
        ):
            yield event
        
    except Exception as e:
        logger.exception("流式查询处理异常")
        yield _send_event("error", {"message": f"内部服务器错误: {str(e)}"})


async def _stream_chat_response(
    context: SkillContext,
    skill_router: SkillRouter,
    session_manager: SessionManager,
    session_id: str
) -> AsyncGenerator[str, None]:
    yield _send_event("thinking", {
        "step": "chat",
        "status": "start",
        "message": "正在生成回复..."
    })
    
    try:
        chat_skill = skill_router.get_skill(SkillType.CHAT)
        if chat_skill is None:
            yield _send_event("error", {"message": "Chat Skill 未注册"})
            return
        
        result = await chat_skill.execute(context)
        
        response_text = result.response or "抱歉，我无法回答这个问题。"
        
        for char in response_text:
            yield _send_event("explanation", {"text": char})
            await asyncio.sleep(0.01)
        
        yield _send_event("thinking", {
            "step": "chat",
            "status": "done",
            "message": "回复生成完成"
        })
        
        assistant_msg = Message(
            role="assistant",
            content=response_text,
            result_summary="闲聊回复"
        )
        session_manager.add_message(session_id, assistant_msg)
        
        yield _send_event("done", {
            "session_id": session_id,
            "skill_type": "chat"
        })
        
    except Exception as e:
        logger.error(f"[StreamChat] 处理失败: {e}")
        yield _send_event("error", {"message": f"回复生成失败: {str(e)}"})


async def _stream_sql_response(
    context: SkillContext,
    skill_router: SkillRouter,
    session_manager: SessionManager,
    session_id: str,
    settings: Settings,
    max_retries: int,
    thinking_steps: list
) -> AsyncGenerator[str, None]:
    rag_client = get_rag_client()
    
    if context.use_rag and rag_client:
        yield _send_event("thinking", {
            "step": "rag",
            "status": "start",
            "message": "正在检索相关知识..."
        })
        thinking_steps.append({"step": "rag", "message": "检索相关知识"})
        
        try:
            schema_context = await rag_client.retrieve_relevant_schema(
                context.user_input, 
                context.db_url
            )
            context.schema_context = schema_context
            yield _send_event("thinking", {
                "step": "rag",
                "status": "done",
                "message": f"检索完成，获取了 {len(schema_context) if schema_context else 0} 字符上下文"
            })
        except Exception as e:
            yield _send_event("thinking", {
                "step": "rag",
                "status": "warning",
                "message": f"检索失败: {str(e)}"
            })
    
    yield _send_event("thinking", {
        "step": "generate_sql",
        "status": "start",
        "message": "正在生成 SQL..."
    })
    thinking_steps.append({"step": "generate_sql", "message": "生成 SQL"})
    
    from NeurSQL.core.sql_generator import generate_sql
    from NeurSQL.core.safety import is_readonly
    from NeurSQL.core.executor import execute_sql
    
    sql = None
    try:
        sql = generate_sql(
            context.user_input, 
            context.db_url, 
            getattr(context, 'schema_context', None),
            getattr(context, 'compact_context', '')
        )
        yield _send_event("sql", {"sql": sql})
        yield _send_event("thinking", {
            "step": "generate_sql",
            "status": "done",
            "message": "SQL 生成完成"
        })
    except Exception as e:
        yield _send_event("thinking", {
            "step": "generate_sql",
            "status": "error",
            "message": f"SQL 生成失败: {str(e)}"
        })
        yield _send_event("error", {"message": f"SQL 生成失败: {str(e)}"})
        return
    
    if not is_readonly(sql):
        yield _send_event("error", {"message": "出于安全考虑，只允许执行只读查询（SELECT）"})
        return
    
    yield _send_event("thinking", {
        "step": "execute",
        "status": "start",
        "message": "正在执行 SQL..."
    })
    thinking_steps.append({"step": "execute", "message": "执行 SQL"})
    
    result = execute_sql(context.db_url, sql)
    
    corrections = []
    if not result["success"]:
        yield _send_event("thinking", {
            "step": "fix",
            "status": "start",
            "message": "SQL 执行失败，尝试自动修正..."
        })
        thinking_steps.append({"step": "fix", "message": "自动修正 SQL"})
        
        from NeurSQL.core.sql_fixer import SQLFixer
        sql_fixer = SQLFixer(settings, max_retries=max_retries or 3)
        
        try:
            fix_result = await sql_fixer.fix_with_retry(
                sql=sql,
                error_message=result["error"],
                db_url=context.db_url,
                schema_context=getattr(context, 'schema_context', '') or '',
                max_retries=max_retries or 3
            )
            
            if fix_result:
                sql = fix_result.sql
                result = execute_sql(context.db_url, sql)
                corrections = fix_result.attempts
                
                yield _send_event("sql", {"sql": sql, "corrected": True})
                yield _send_event("thinking", {
                    "step": "fix",
                    "status": "done" if result["success"] else "error",
                    "message": "修正成功" if result["success"] else "修正后仍失败"
                })
        except Exception as e:
            yield _send_event("thinking", {
                "step": "fix",
                "status": "error",
                "message": f"修正失败: {str(e)}"
            })
    
    if not result["success"]:
        yield _send_event("thinking", {
            "step": "execute",
            "status": "error",
            "message": f"执行失败: {result['error']}"
        })
        yield _send_event("error", {"message": f"SQL 执行失败: {result['error']}"})
        return
    
    yield _send_event("thinking", {
        "step": "execute",
        "status": "done",
        "message": f"执行成功，返回了 {len(result.get('rows', []))} 条记录"
    })
    
    yield _send_event("result", {
        "rows": result.get("rows", []),
        "columns": result.get("columns", []),
        "row_count": len(result.get("rows", []))
    })
    
    yield _send_event("thinking", {
        "step": "explain",
        "status": "start",
        "message": "正在生成解释..."
    })
    thinking_steps.append({"step": "explain", "message": "生成解释"})
    
    explanation = ""
    if result.get("rows"):
        try:
            from NeurSQL.core.executor import explain_result
            result_sample = f"共 {len(result['rows'])} 条记录，前 5 条：\n"
            for row in result["rows"][:5]:
                result_sample += f"{row}\n"
            explanation = explain_result(context.user_input, sql, result_sample)
        except Exception:
            explanation = f"查询返回了 {len(result['rows'])} 条记录。"
    else:
        explanation = await _generate_empty_result_explanation(
            context.user_input, sql, context.compact_context
        )
    
    for char in explanation:
        yield _send_event("explanation", {"text": char})
        await asyncio.sleep(0.01)
    
    yield _send_event("thinking", {
        "step": "explain",
        "status": "done",
        "message": "解释生成完成"
    })
    
    assistant_msg = Message(
        role="assistant",
        content=explanation,
        sql=sql,
        result_summary=f"成功: {len(result.get('rows', []))} 条记录"
    )
    session_manager.add_message(session_id, assistant_msg)
    
    session = session_manager.get_session(session_id)
    if session:
        ContextProcessor.update_session_context(
            session,
            sql=sql,
            question=context.original_input or context.user_input,
            result_summary=f"{len(result.get('rows', []))} 条记录"
        )
    
    yield _send_event("done", {
        "session_id": session_id,
        "sql": sql,
        "thinking_steps": thinking_steps,
        "corrections": corrections,
        "skill_type": "sql_query"
    })


async def _generate_empty_result_explanation(
    user_input: str,
    sql: str,
    compact_context: str = ""
) -> str:
    try:
        from langchain_openai import ChatOpenAI
        from langchain_core.messages import HumanMessage
        from NeurSQL.config.settings import Settings
        
        settings = Settings()
        
        if not settings.openai_api_key:
            return "查询成功，但没有找到匹配的数据。可能数据库中没有相关记录，或者查询条件过于严格。"
        
        llm = ChatOpenAI(
            model=settings.llm_model,
            openai_api_key=settings.openai_api_key,
            openai_api_base=settings.openai_api_base,
            temperature=0.3
        )
        
        context_info = f"\n\n上下文状态:\n{compact_context}" if compact_context else ""
        
        prompt = f"""用户问题: {user_input}

执行的 SQL:
{sql}
{context_info}

查询执行成功，但没有返回任何数据。请分析可能的原因并给出友好的解释。

可能的原因包括：
1. 数据库中确实没有相关数据
2. 查询条件过于严格
3. 用户提到的概念在数据库中不存在（如"买的"可能没有对应的字段或表）
4. 数据可能被删除或尚未录入

请用简洁友好的语言解释情况，并给出可能的建议。不要提及 SQL 技术细节。"""

        response = await llm.ainvoke([HumanMessage(content=prompt)])
        return response.content
        
    except Exception as e:
        logger.warning(f"[EmptyResult] 生成解释失败: {e}")
        return "查询成功，但没有找到匹配的数据。可能数据库中没有相关记录，或者查询条件过于严格。您可以尝试调整查询条件或换一种表述方式。"


async def _stream_multi_step_response(
    context: SkillContext,
    skill_router: SkillRouter,
    session_manager: SessionManager,
    session_id: str
) -> AsyncGenerator[str, None]:
    yield _send_event("thinking", {
        "step": "multi_step",
        "status": "start",
        "message": "正在规划多步查询..."
    })
    
    try:
        multi_step_skill = skill_router.get_skill(SkillType.MULTI_STEP_QUERY)
        if multi_step_skill is None:
            yield _send_event("error", {"message": "Multi-Step Skill 未注册"})
            return
        
        result = await multi_step_skill.execute(context)
        
        if result.success and result.data:
            if result.data.get("sql"):
                yield _send_event("sql", {"sql": result.data["sql"]})
            
            if result.data.get("result"):
                yield _send_event("result", {
                    "rows": result.data["result"].get("rows", []),
                    "columns": result.data["result"].get("columns", []),
                    "row_count": len(result.data["result"].get("rows", []))
                })
        
        response_text = result.response or "多步查询完成。"
        for char in response_text:
            yield _send_event("explanation", {"text": char})
            await asyncio.sleep(0.01)
        
        yield _send_event("thinking", {
            "step": "multi_step",
            "status": "done",
            "message": "多步查询完成"
        })
        
        assistant_msg = Message(
            role="assistant",
            content=response_text,
            sql=result.data.get("sql") if result.data else None,
            result_summary=f"成功: {result.success}"
        )
        session_manager.add_message(session_id, assistant_msg)
        
        yield _send_event("done", {
            "session_id": session_id,
            "skill_type": "multi_step_query"
        })
        
    except Exception as e:
        logger.error(f"[StreamMultiStep] 处理失败: {e}")
        yield _send_event("error", {"message": f"多步查询失败: {str(e)}"})


async def _stream_analytics_response(
    context: SkillContext,
    skill_router: SkillRouter,
    session_manager: SessionManager,
    session_id: str
) -> AsyncGenerator[str, None]:
    yield _send_event("thinking", {
        "step": "analytics",
        "status": "start",
        "message": "正在进行数据分析..."
    })
    
    try:
        analytics_skill = skill_router.get_skill(SkillType.DATA_ANALYTICS)
        if analytics_skill is None:
            yield _send_event("error", {"message": "Analytics Skill 未注册"})
            return
        
        result = await analytics_skill.execute(context)
        
        if result.success and result.data:
            if result.data.get("sql"):
                yield _send_event("sql", {"sql": result.data["sql"]})
            
            if result.data.get("result"):
                yield _send_event("result", {
                    "rows": result.data["result"].get("rows", []),
                    "columns": result.data["result"].get("columns", []),
                    "row_count": len(result.data["result"].get("rows", []))
                })
        
        response_text = result.response or "数据分析完成。"
        for char in response_text:
            yield _send_event("explanation", {"text": char})
            await asyncio.sleep(0.01)
        
        yield _send_event("thinking", {
            "step": "analytics",
            "status": "done",
            "message": "数据分析完成"
        })
        
        assistant_msg = Message(
            role="assistant",
            content=response_text,
            sql=result.data.get("sql") if result.data else None,
            result_summary=f"成功: {result.success}"
        )
        session_manager.add_message(session_id, assistant_msg)
        
        yield _send_event("done", {
            "session_id": session_id,
            "skill_type": "data_analytics"
        })
        
    except Exception as e:
        logger.error(f"[StreamAnalytics] 处理失败: {e}")
        yield _send_event("error", {"message": f"数据分析失败: {str(e)}"})


@app.post("/query/stream")
async def query_stream(
    request: QueryRequest,
    db_manager: DatabaseManager = Depends(get_db_manager),
    skill_router: Optional[SkillRouter] = Depends(get_skill_router),
    session_manager: SessionManager = Depends(get_session_manager)
):
    return StreamingResponse(
        stream_query_generator(request, db_manager, skill_router, session_manager),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


@app.get("/sessions")
async def list_sessions(session_manager: SessionManager = Depends(get_session_manager)):
    return session_manager.list_sessions()


@app.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    session_manager: SessionManager = Depends(get_session_manager)
):
    session_manager.delete_session(session_id)
    return {"success": True}


@app.get("/corrections", response_model=CorrectionHistoryResponse)
async def get_correction_history(
    limit: int = 50,
    skill_router: Optional[SkillRouter] = Depends(get_skill_router)
):
    if skill_router is None:
        return CorrectionHistoryResponse(corrections=[], total=0)
    
    sql_skill = skill_router.get_skill(SkillType.SQL_QUERY)
    
    if sql_skill is None or not hasattr(sql_skill, 'get_correction_history'):
        return CorrectionHistoryResponse(corrections=[], total=0)
    
    history = sql_skill.get_correction_history(limit=limit)
    corrections = [CorrectionRecord(**c) for c in history]
    
    return CorrectionHistoryResponse(
        corrections=corrections,
        total=len(corrections)
    )


@app.get("/corrections/statistics", response_model=CorrectionStatisticsResponse)
async def get_correction_statistics(
    skill_router: Optional[SkillRouter] = Depends(get_skill_router)
):
    if skill_router is None:
        return CorrectionStatisticsResponse(
            total_corrections=0,
            successful_corrections=0,
            failed_corrections=0,
            success_rate=0.0,
            avg_attempts=0.0
        )
    
    sql_skill = skill_router.get_skill(SkillType.SQL_QUERY)
    
    if sql_skill is None or not hasattr(sql_skill, 'get_correction_statistics'):
        return CorrectionStatisticsResponse(
            total_corrections=0,
            successful_corrections=0,
            failed_corrections=0,
            success_rate=0.0,
            avg_attempts=0.0
        )
    
    stats = sql_skill.get_correction_statistics()
    return CorrectionStatisticsResponse(**stats)


@app.get("/config", response_model=ConfigResponse)
async def get_config(settings: Settings = Depends(get_settings)):
    return ConfigResponse(
        database_url=settings.database_url,
        openai_api_key=settings.openai_api_key,
        openai_api_base=settings.openai_api_base,
        llm_model=settings.llm_model,
        embedding_api_key=settings.embedding_api_key,
        embedding_api_base=settings.embedding_api_base,
        embedding_model=settings.embedding_model,
        embedding_dim=settings.embedding_dim,
        lightrag_enabled=settings.lightrag_enabled,
        sql_fixer_enabled=getattr(settings, 'sql_fixer_enabled', True),
        sql_fixer_max_retries=getattr(settings, 'sql_fixer_max_retries', 3)
    )


@app.post("/config", response_model=ConfigResponse)
async def update_config(
    request: ConfigUpdateRequest,
    settings: Settings = Depends(get_settings)
):
    old_db_url = settings.database_url
    
    if request.database_url is not None:
        settings.database_url = request.database_url
    if request.openai_api_key is not None:
        settings.openai_api_key = request.openai_api_key
    if request.openai_api_base is not None:
        settings.openai_api_base = request.openai_api_base
    if request.llm_model is not None:
        settings.llm_model = request.llm_model
    if request.embedding_api_key is not None:
        settings.embedding_api_key = request.embedding_api_key
    if request.embedding_api_base is not None:
        settings.embedding_api_base = request.embedding_api_base
    if request.embedding_model is not None:
        settings.embedding_model = request.embedding_model
    if request.embedding_dim is not None:
        settings.embedding_dim = request.embedding_dim
    if request.lightrag_enabled is not None:
        settings.lightrag_enabled = request.lightrag_enabled
    if request.sql_fixer_enabled is not None:
        settings.sql_fixer_enabled = request.sql_fixer_enabled
    if request.sql_fixer_max_retries is not None:
        settings.sql_fixer_max_retries = request.sql_fixer_max_retries
    
    settings.save()
    
    if old_db_url != settings.database_url:
        reset_clients()
        await initialize_rag()
    
    return ConfigResponse(
        database_url=settings.database_url,
        openai_api_key=settings.openai_api_key,
        openai_api_base=settings.openai_api_base,
        llm_model=settings.llm_model,
        embedding_api_key=settings.embedding_api_key,
        embedding_api_base=settings.embedding_api_base,
        embedding_model=settings.embedding_model,
        embedding_dim=settings.embedding_dim,
        lightrag_enabled=settings.lightrag_enabled,
        sql_fixer_enabled=getattr(settings, 'sql_fixer_enabled', True),
        sql_fixer_max_retries=getattr(settings, 'sql_fixer_max_retries', 3)
    )


@app.post("/config/reset", response_model=ConfigResponse)
async def reset_config():
    config_file = Path.home() / ".NeurSQL" / "config.yaml"
    if config_file.exists():
        config_file.unlink()
    
    reset_settings()
    reset_clients()
    settings = get_settings()
    
    return ConfigResponse(
        database_url=settings.database_url,
        openai_api_key=settings.openai_api_key,
        openai_api_base=settings.openai_api_base,
        llm_model=settings.llm_model,
        embedding_api_key=settings.embedding_api_key,
        embedding_api_base=settings.embedding_api_base,
        embedding_model=settings.embedding_model,
        embedding_dim=settings.embedding_dim,
        lightrag_enabled=settings.lightrag_enabled,
        sql_fixer_enabled=getattr(settings, 'sql_fixer_enabled', True),
        sql_fixer_max_retries=getattr(settings, 'sql_fixer_max_retries', 3)
    )


@app.post("/config/test")
async def test_config(settings: Settings = Depends(get_settings)):
    from sqlalchemy import create_engine, text
    
    result = {
        "database": {"success": False, "error": None},
        "api": {"success": False, "error": None}
    }
    
    try:
        engine = create_engine(settings.database_url)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        result["database"]["success"] = True
    except Exception as e:
        result["database"]["error"] = str(e)
    
    try:
        from langchain_openai import ChatOpenAI
        llm = ChatOpenAI(
            model=settings.llm_model,
            api_key=settings.openai_api_key,
            base_url=settings.openai_api_base
        )
        llm.invoke("Hi")
        result["api"]["success"] = True
    except Exception as e:
        result["api"]["error"] = str(e)
    
    return result


@app.post("/rag/reindex")
async def rag_reindex(force: bool = False):
    success = await reindex_schema(force=force)
    return {"success": success}


@app.get("/rag/status")
async def rag_status(rag_client: Optional[LightRAGClient] = Depends(get_rag_client)):
    if rag_client is None:
        return {"enabled": False, "databases": []}
    
    return {
        "enabled": True,
        "databases": rag_client.get_all_databases(),
        "indexed_tables": {
            db: list(tables)
            for db, tables in rag_client._indexed_tables.items()
        }
    }


@app.get("/skills/status")
async def skills_status(skill_router: Optional[SkillRouter] = Depends(get_skill_router)):
    if skill_router is None:
        return {"enabled": False, "skills": []}
    
    skills_info = []
    for skill in skill_router._skills.values():
        info = {
            "name": skill.name, 
            "type": skill.skill_type.value, 
            "description": skill.description
        }
        if hasattr(skill, 'auto_fix'):
            info["auto_fix"] = skill.auto_fix
        if hasattr(skill, 'max_retries'):
            info["max_retries"] = skill.max_retries
        skills_info.append(info)
    
    return {
        "enabled": True,
        "skills": skills_info
    }
