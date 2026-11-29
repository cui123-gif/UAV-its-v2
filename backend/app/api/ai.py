"""Authenticated enterprise assistant APIs."""
import json
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user, require_perm
from app.core.redis_client import get_redis, _key
from app.db import get_db
from app.schemas.ai import ChatIn, ReportIn
from app.services import ai_client as vision_client
from app.services.ai_context import build_report_context
from app.services.audit import write_audit
from app.services.llm_client import LLMClient, LLMServiceError

router = APIRouter(prefix="/ai", tags=["企业 AI 助手"])
settings = get_settings()
_rate_buckets: dict[str, deque[float]] = defaultdict(deque)
DISCLAIMER = "AI 生成内容仅供辅助决策，请结合现场核验和人工复核。"
SYSTEM_PROMPT = """你是 UAV-ITS 无人机巡检交通设施巡检系统的企业智能助手"小路"。
你熟悉公路交通设施、无人机巡检、病害识别、复核、工单和养护闭环。
危害等级必须按本系统 v2 口径表达：Ⅰ级轻微、Ⅱ级一般、Ⅲ级严重、Ⅳ级危急。
回答应使用中文、专业、简洁、可执行；不得把模型判断冒充现场结论，并提示必要的人工复核。"""


def _configured() -> bool:
    return bool(settings.llm_enabled and settings.llm_api_key.strip())


def _limit(user, scope: str, limit: int) -> None:
    r = get_redis()
    if r is not None:
        key = _key(f"rate:{scope}:{user.id}")
        now = time.time()
        pipe = r.pipeline()
        pipe.zremrangebyscore(key, 0, now - 60)
        pipe.zadd(key, {f"{now}": now})
        pipe.zcard(key)
        pipe.expire(key, 70)
        results = pipe.execute()
        if results[2] > limit:
            raise HTTPException(429, "请求过于频繁，请稍后重试")
        return
    now = time.monotonic()
    key = f"{scope}:{user.id}"
    bucket = _rate_buckets[key]
    while bucket and now - bucket[0] >= 60:
        bucket.popleft()
    if len(bucket) >= limit:
        raise HTTPException(429, "请求过于频繁，请稍后重试")
    bucket.append(now)


def _call(messages: list[dict], temperature: float, max_tokens: int) -> str:
    try:
        return LLMClient().chat(messages, temperature, max_tokens)
    except LLMServiceError as exc:
        raise HTTPException(exc.status_code, exc.public_message) from exc


AGENT_TOOLS = [
    {"type": "function", "function": {
        "name": "query_tasks",
        "description": "查询巡检任务列表，可按状态过滤，返回最近 20 条",
        "parameters": {"type": "object", "properties": {
            "status": {"type": "string", "description": "任务状态：pending/running/paused/completed/aborted/cancelled"},
        }},
    }},
    {"type": "function", "function": {
        "name": "query_detections",
        "description": "查询病害检测结果，可按任务 ID 和最小危害等级过滤，返回最近 50 条",
        "parameters": {"type": "object", "properties": {
            "task_id": {"type": "integer", "description": "任务 ID"},
            "min_level": {"type": "integer", "description": "最小危害等级 1-4"},
        }},
    }},
    {"type": "function", "function": {
        "name": "query_orders",
        "description": "查询处置工单列表，可按状态过滤，返回最近 20 条",
        "parameters": {"type": "object", "properties": {
            "status": {"type": "string", "description": "工单状态：pending/processing/completed/cancelled"},
        }},
    }},
    {"type": "function", "function": {
        "name": "get_dashboard_stats",
        "description": "获取系统统计概要：任务数、病害数、工单数、病害等级分布",
        "parameters": {"type": "object", "properties": {}},
    }},
]


def _execute_tool(db: Session, name: str, arguments: dict) -> str:
    from app.models import Task, Detection, WorkOrder
    from sqlalchemy import func
    if name == "query_tasks":
        q = db.query(Task)
        if arguments.get("status"):
            q = q.filter(Task.status == arguments["status"])
        rows = q.order_by(Task.id.desc()).limit(20).all()
        return json.dumps([{"id": r.id, "code": r.code, "name": r.name,
                            "status": r.status, "progress": r.progress_percent,
                            "image_count": r.image_count} for r in rows], ensure_ascii=False)
    if name == "query_detections":
        q = db.query(Detection)
        if arguments.get("task_id"):
            q = q.filter(Detection.task_id == arguments["task_id"])
        if arguments.get("min_level"):
            q = q.filter(Detection.level >= arguments["min_level"])
        rows = q.order_by(Detection.id.desc()).limit(50).all()
        return json.dumps([{"id": r.id, "cls": r.cls, "level": r.level,
                            "conf": float(r.conf) if r.conf else None,
                            "review_status": r.review_status,
                            "task_id": r.task_id} for r in rows], ensure_ascii=False)
    if name == "query_orders":
        q = db.query(WorkOrder)
        if arguments.get("status"):
            q = q.filter(WorkOrder.status == arguments["status"])
        rows = q.order_by(WorkOrder.id.desc()).limit(20).all()
        return json.dumps([{"id": r.id, "code": r.code, "title": r.title,
                            "status": r.status, "priority": r.priority} for r in rows], ensure_ascii=False)
    if name == "get_dashboard_stats":
        return json.dumps({
            "tasks": db.query(func.count(Task.id)).scalar() or 0,
            "detections": db.query(func.count(Detection.id)).scalar() or 0,
            "orders": db.query(func.count(WorkOrder.id)).scalar() or 0,
        }, ensure_ascii=False)
    return json.dumps({"error": f"未知工具 {name}"}, ensure_ascii=False)


def _agent_chat(db: Session, messages: list[dict], temperature: float, max_tokens: int) -> str:
    """工具调用 Agent 循环：LLM → tool_calls → 执行 → 喂回，最多 5 轮。"""
    try:
        client = LLMClient()
    except LLMServiceError as exc:
        raise HTTPException(exc.status_code, exc.public_message) from exc
    for _ in range(5):
        try:
            result = client.chat_with_tools(messages, AGENT_TOOLS, temperature, max_tokens)
        except LLMServiceError as exc:
            raise HTTPException(exc.status_code, exc.public_message) from exc
        tool_calls = result.get("tool_calls")
        if not tool_calls:
            content = result.get("content") or "（助手未返回内容）"
            return content
        messages.append({"role": "assistant", "content": result.get("content") or "",
                         "tool_calls": tool_calls})
        for tc in tool_calls:
            fn = tc.get("function", {})
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            tool_result = _execute_tool(db, fn.get("name", ""), args)
            messages.append({"role": "tool", "tool_call_id": tc.get("id", ""),
                             "content": tool_result})
    return "工具调用轮次超限，请简化问题后重试。"


@router.get("/status")
def status(_user=Depends(get_current_user)):
    vision_status = "offline"
    try:
        health = vision_client.health()
        vision_status = "online" if health.get("ok", True) else "degraded"
        if health.get("model_loaded") is False:
            vision_status = "unconfigured"
    except Exception:
        vision_status = "offline"
    return {
        "llm": {"enabled": bool(settings.llm_enabled), "configured": _configured(), "model": settings.llm_model},
        "vision": {"status": vision_status},
    }


@router.post("/chat")
def chat(body: ChatIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    if not _configured():
        raise HTTPException(503, "企业大模型尚未配置")
    _limit(user, "chat", 10)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(message.model_dump() for message in body.messages)
    reply = _agent_chat(db, messages, temperature=0.35, max_tokens=1200)
    return {"reply": reply, "disclaimer": DISCLAIMER}


@router.post("/report")
def report(body: ReportIn, request: Request, db: Session = Depends(get_db),
           user=Depends(require_perm("ai:report"))):
    if not _configured():
        raise HTTPException(503, "企业大模型尚未配置")
    _limit(user, "report", 3)
    try:
        context = build_report_context(db, body.task_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    prompt = "基于以下系统真实数据形成巡检研判报告。只引用输入中存在的事实；缺失信息标为待核验。"
    if body.instruction:
        prompt += f"\n用户补充要求：{body.instruction}"
    prompt += "\n结构化数据：" + json.dumps(context, ensure_ascii=False, separators=(",", ":"))
    reply = _call([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ], temperature=0.2, max_tokens=2500)
    write_audit(db, user, "ai:report", f"task:{body.task_id}", {
        "task_id": body.task_id,
        "detection_count": context["summary"].get("detection_count", 0),
        "truncated": context.get("truncated", {}),
    }, request)
    return {"reply": reply, "disclaimer": DISCLAIMER, "context_meta": {
        "task_id": body.task_id, "truncated": context.get("truncated", {}),
    }}
