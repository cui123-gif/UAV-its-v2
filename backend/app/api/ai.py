"""Authenticated enterprise assistant APIs."""
import json
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user, require_perm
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
SYSTEM_PROMPT = """你是 UAV-ITS 无人机巡检交通设施巡检系统的企业智能助手“小路”。
你熟悉公路交通设施、无人机巡检、病害识别、复核、工单和养护闭环。
危害等级必须按本系统 v2 口径表达：Ⅰ级轻微、Ⅱ级一般、Ⅲ级严重、Ⅳ级危急。
回答应使用中文、专业、简洁、可执行；不得把模型判断冒充现场结论，并提示必要的人工复核。"""


def _configured() -> bool:
    return bool(settings.llm_enabled and settings.llm_api_key.strip())


def _limit(user, scope: str, limit: int) -> None:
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
def chat(body: ChatIn, user=Depends(get_current_user)):
    if not _configured():
        raise HTTPException(503, "企业大模型尚未配置")
    _limit(user, "chat", 10)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(message.model_dump() for message in body.messages)
    reply = _call(messages, temperature=0.35, max_tokens=1200)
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
