"""Authenticated enterprise assistant APIs."""
import json
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.assessments import lock_assessable_detection
from app.core.config import get_settings
from app.core.deps import get_current_user, require_perm
from app.core.redis_client import get_redis, _key
from app.db import get_db
from app.schemas.ai import (
    AssessmentDraftIn, ChatIn, HardExampleAnnotateIn, HardExampleIn,
    OrderDraftIn, ReportDraftIn, ReportIn, ScreenIn, SubmitIn, VerifyIn,
)
from app.services import ai_client as vision_client
from app.services.ai_context import build_report_context
from app.services.audit import write_audit
from app.services.llm_client import LLMClient, LLMServiceError
from app.services.prompt_loader import render as render_prompt
from app.services.roi_utils import crop_full_frame, crop_roi
from app.services.screening_sample import select_candidates
from app.services.vlm_judge import judge as vlm_judge
from app.services.hard_example import collect as collect_hard_example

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
    {"type": "function", "function": {
        "name": "get_signed_image",
        "description": "取影像签名访问地址，返回 {url, expires_in}",
        "parameters": {"type": "object", "properties": {
            "image_id": {"type": "integer", "description": "影像 ID"},
        }, "required": ["image_id"]},
    }},
    {"type": "function", "function": {
        "name": "export_report_draft",
        "description": "生成报告草稿数据（不落库），返回 {summary, detections, orders}",
        "parameters": {"type": "object", "properties": {
            "task_id": {"type": "integer", "description": "任务 ID"},
        }, "required": ["task_id"]},
    }},
    {"type": "function", "function": {
        "name": "query_assessments",
        "description": "查评估列表，按最小危害等级过滤，返回最近 50 条",
        "parameters": {"type": "object", "properties": {
            "min_level": {"type": "integer", "description": "最小危害等级 1-4"},
        }},
    }},
    {"type": "function", "function": {
        "name": "query_judgements",
        "description": "查 VLM 判定记录，按影像 ID 过滤",
        "parameters": {"type": "object", "properties": {
            "image_id": {"type": "integer", "description": "影像 ID"},
        }, "required": ["image_id"]},
    }},
]


def _execute_tool(db: Session, name: str, arguments: dict) -> str:
    from app.models import Task, Detection, WorkOrder, Assessment, AiJudgement, Image
    from app.services.media_access import signed_image_url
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
    if name == "get_signed_image":
        image = db.get(Image, arguments.get("image_id"))
        if image is None:
            return json.dumps({"error": "影像不存在"}, ensure_ascii=False)
        return json.dumps({"url": signed_image_url(image.storage_path),
                            "expires_in": 300}, ensure_ascii=False)
    if name == "export_report_draft":
        try:
            ctx = build_report_context(db, arguments.get("task_id"))
        except LookupError as exc:
            return json.dumps({"error": str(exc)}, ensure_ascii=False)
        return json.dumps(ctx, ensure_ascii=False)[:8000]
    if name == "query_assessments":
        q = db.query(Assessment)
        if arguments.get("min_level"):
            q = q.filter(Assessment.level >= arguments["min_level"])
        rows = q.order_by(Assessment.id.desc()).limit(50).all()
        return json.dumps([{"id": r.id, "detection_id": r.detection_id,
                            "level": r.level, "source": r.source} for r in rows],
                          ensure_ascii=False)
    if name == "query_judgements":
        rows = (db.query(AiJudgement)
                .filter(AiJudgement.image_id == arguments.get("image_id"))
                .order_by(AiJudgement.id.desc()).limit(50).all())
        return json.dumps([{"id": r.id, "status": r.status, "cls": r.cls,
                            "is_disease": r.is_disease, "confidence": float(r.confidence) if r.confidence else None,
                            "model_id": r.model_id} for r in rows], ensure_ascii=False)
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

# ---------------- VLM 认知层端点 ----------------

def _read_image_bytes(storage_path: str) -> bytes:
    """Read image bytes from local disk or OBS. Raises HTTPException on failure."""
    from app.services import obs
    if obs.is_enabled():
        try:
            obj = obs._client().get_object(
                Bucket=settings.obs_bucket, Key=obs._full_key(storage_path))
            return obj["Body"].read()
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, "OBS 影像读取失败，存储服务不可用")
    path = (settings.upload_path / storage_path).resolve()
    root = settings.upload_path.resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(400, "影像文件不可访问")
    return path.read_bytes()


def _judgement_to_out(result, image_id=None, detection_id=None) -> dict:
    return {
        "id": None, "image_id": image_id, "detection_id": detection_id,
        "is_disease": result.is_disease, "cls": result.cls,
        "severity_hint": result.severity_hint, "evidence": result.evidence,
        "confidence": result.confidence, "is_decidable": result.is_decidable,
        "status": result.status, "model_id": result.model_id,
        "prompt_version": result.prompt_version, "latency_ms": result.latency_ms,
        "token_usage": result.token_usage, "cache_hit": result.cache_hit,
    }


@router.post("/screen")
def screen(body: ScreenIn, request: Request, db: Session = Depends(get_db),
           user=Depends(require_perm("task:write"))):
    _limit(user, "vlm:screen", 3)
    from app.models import VideoInspectionJob, Image
    job = db.get(VideoInspectionJob, body.job_id)
    if job is None:
        raise HTTPException(404, "视频任务不存在")
    try:
        candidates = select_candidates(body.job_id, body.interval_seconds, body.max_frames, db)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    results = []
    degraded_count = 0
    cache_hit_count = 0
    for c in candidates:
        image = db.get(Image, c.image_id)
        if image is None:
            degraded_count += 1
            continue
        try:
            img_bytes = _read_image_bytes(image.storage_path)
            image_b64, roi_checksum = crop_full_frame(img_bytes)
        except HTTPException:
            degraded_count += 1
            results.append(_judgement_to_out(
                type("R", (), {"status": "degraded", "is_disease": None, "cls": None,
                               "severity_hint": None, "evidence": None, "confidence": None,
                               "is_decidable": True, "model_id": None, "prompt_version": None,
                               "latency_ms": None, "token_usage": None, "cache_hit": False})(),
                image_id=c.image_id))
            continue
        result = vlm_judge(image_b64, roi_checksum, "screen", "v1.0.0",
                           {"frame_index": c.frame_index, "is_positive": c.is_positive},
                           db, image_id=c.image_id)
        out = _judgement_to_out(result, image_id=c.image_id)
        results.append(out)
        if result.status == "degraded":
            degraded_count += 1
        if result.cache_hit:
            cache_hit_count += 1

    write_audit(db, user, "ai:screen", f"job:{body.job_id}", {
        "job_id": body.job_id, "sampled_count": len(candidates),
        "degraded_count": degraded_count, "cache_hit_count": cache_hit_count,
    }, request)
    return {
        "job_id": body.job_id, "sampled_count": len(candidates),
        "results": results, "degraded_count": degraded_count,
        "cache_hit_count": cache_hit_count,
    }


@router.post("/verify")
def verify(body: VerifyIn, request: Request, db: Session = Depends(get_db),
           user=Depends(require_perm("review:write"))):
    _limit(user, "vlm:verify", 10)
    from app.models import Detection, Image
    from app.services.params import number as param_number
    conf_min = param_number(db, "vlm_review_conf_min") or settings.vlm_review_conf_min
    conf_max = param_number(db, "vlm_review_conf_max") or settings.vlm_review_conf_max

    results = []
    skipped = []
    for did in body.detection_ids:
        det = db.get(Detection, did)
        if det is None:
            skipped.append({"detection_id": did, "reason": "not_found"})
            continue
        conf = float(det.conf) if det.conf is not None else 0.0
        if conf < conf_min or conf > conf_max:
            skipped.append({"detection_id": did, "reason": "conf_out_of_range"})
            continue
        image = db.get(Image, det.image_id)
        if image is None:
            skipped.append({"detection_id": did, "reason": "image_not_found"})
            continue
        try:
            img_bytes = _read_image_bytes(image.storage_path)
            bbox = [float(det.bbox_x or 0), float(det.bbox_y or 0),
                    float(det.bbox_w or 0), float(det.bbox_h or 0)]
            image_b64, roi_checksum = crop_roi(img_bytes, bbox)
        except (HTTPException, ValueError):
            det.review_status = "pending"
            skipped.append({"detection_id": did, "reason": "image_unreadable"})
            continue
        result = vlm_judge(image_b64, roi_checksum, "verify", "v1.0.0",
                           {"detection_id": did, "cls": det.cls, "conf": conf},
                           db, detection_id=did, image_id=det.image_id)
        results.append(_judgement_to_out(result, image_id=det.image_id, detection_id=did))
        if result.status in ("undecidable", "invalid", "degraded"):
            det.review_status = "pending"

    db.commit()
    write_audit(db, user, "ai:verify", f"detections:{len(body.detection_ids)}", {
        "verified": len(results), "skipped": len(skipped),
    }, request)
    return {"results": results, "skipped": skipped}


@router.post("/submit")
def submit(body: SubmitIn, request: Request, db: Session = Depends(get_db),
           user=Depends(require_perm("review:write"))):
    _limit(user, "vlm:submit", 20)
    from app.models import Image
    image = db.get(Image, body.image_id)
    if image is None:
        raise HTTPException(404, "影像不存在")
    try:
        img_bytes = _read_image_bytes(image.storage_path)
        image_b64, roi_checksum = crop_roi(img_bytes, body.bbox)
    except HTTPException as exc:
        raise exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    result = vlm_judge(image_b64, roi_checksum, "submit", "v1.0.0",
                       body.context or {}, db, image_id=body.image_id)
    write_audit(db, user, "ai:submit", f"image:{body.image_id}", {
        "image_id": body.image_id, "status": result.status,
        "submitted_by": user.username,
    }, request)
    return _judgement_to_out(result, image_id=body.image_id)


@router.post("/assessment/draft")
def assessment_draft(body: AssessmentDraftIn, request: Request,
                     db: Session = Depends(get_db),
                     user=Depends(require_perm("assessment:write"))):
    _limit(user, "vlm:assess", 5)
    from app.models import Assessment
    from app.services.assessment import evaluate
    det = lock_assessable_detection(db, body.detection_id, user.role)
    existing = db.query(Assessment).filter_by(detection_id=det.id).with_for_update().first()
    if existing:
        if existing.source != "draft":
            raise HTTPException(409, "该检测已有正式评估，请在评估列表中查看或调整")
        return {"draft_id": existing.id, "level": existing.level,
                "source": "draft", "disclaimer": DISCLAIMER}
    eval_result = evaluate(det)
    draft = Assessment(
        detection_id=body.detection_id, level=eval_result.get("level"),
        dimensions=json.dumps(eval_result.get("dimensions"), ensure_ascii=False),
        risk_index=eval_result.get("risk_index"), source="draft",
        cause_analysis=eval_result.get("cause_analysis"),
        suggestion=eval_result.get("suggestion"),
        est_cost=eval_result.get("est_cost"), assessor_id=user.id,
    )
    db.add(draft)
    db.flush()
    write_audit(db, user, "ai:assessment:draft", f"detection:{body.detection_id}", {
        "detection_id": body.detection_id, "level": eval_result.get("level"),
    }, request)
    return {"draft_id": draft.id, "level": eval_result.get("level"),
            "source": "draft", "disclaimer": DISCLAIMER}


@router.post("/assessment/{draft_id}/confirm")
def assessment_confirm(draft_id: int, request: Request,
                       db: Session = Depends(get_db),
                       user=Depends(require_perm("assessment:write"))):
    from app.models import Assessment
    draft = db.get(Assessment, draft_id, with_for_update=True)
    if draft is None:
        raise HTTPException(404, "草稿不存在")
    if draft.source != "draft":
        raise HTTPException(409, "该评估非草稿状态，无法确认")
    draft.source = "auto"
    write_audit(db, user, "ai:assessment:confirm", f"assessment:{draft_id}", {
        "assessment_id": draft_id, "detection_id": draft.detection_id,
    }, request)
    return {"assessment_id": draft_id, "source": "auto"}


@router.post("/report/draft")
def report_draft(body: ReportDraftIn, request: Request,
                 db: Session = Depends(get_db),
                 user=Depends(require_perm("ai:report"))):
    if not _configured():
        raise HTTPException(503, "企业大模型尚未配置")
    _limit(user, "vlm:report", 3)
    try:
        context = build_report_context(db, body.task_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    prompt = "基于以下数据生成报告草稿（不落库）。" + json.dumps(context, ensure_ascii=False)
    reply = _call([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ], temperature=0.2, max_tokens=2500)
    write_audit(db, user, "ai:report:draft", f"task:{body.task_id}", {
        "task_id": body.task_id,
    }, request)
    return {"reply": reply, "disclaimer": DISCLAIMER}


@router.post("/order/draft")
def order_draft(body: OrderDraftIn, request: Request,
                db: Session = Depends(get_db),
                user=Depends(require_perm("order:manage"))):
    if not _configured():
        raise HTTPException(503, "企业大模型尚未配置")
    _limit(user, "vlm:order", 3)
    from app.models import Detection, Assessment
    det = db.get(Detection, body.detection_id)
    if det is None:
        raise HTTPException(404, "检测记录不存在")
    assessment = db.query(Assessment).filter(Assessment.detection_id == body.detection_id).first()
    prompt = f"基于检测 {body.detection_id}（类别 {det.cls}，等级 {det.level}）生成工单字段草稿（不落库）。"
    if assessment:
        prompt += f" 评估等级 {assessment.level}，建议 {assessment.suggestion}"
    reply = _call([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ], temperature=0.2, max_tokens=1200)
    write_audit(db, user, "ai:order:draft", f"detection:{body.detection_id}", {
        "detection_id": body.detection_id,
    }, request)
    return {"reply": reply, "disclaimer": DISCLAIMER}


@router.get("/judgements")
def list_judgements(image_id: int | None = None, detection_id: int | None = None,
                    model_id: str | None = None, page: int = 1, size: int = 20,
                    db: Session = Depends(get_db),
                    user=Depends(require_perm("review:write"))):
    from app.models import AiJudgement
    from sqlalchemy import func
    q = db.query(AiJudgement)
    if image_id:
        q = q.filter(AiJudgement.image_id == image_id)
    if detection_id:
        q = q.filter(AiJudgement.detection_id == detection_id)
    if model_id:
        q = q.filter(AiJudgement.model_id == model_id)
    total = q.count()
    rows = q.order_by(AiJudgement.id.desc()).offset((page - 1) * size).limit(size).all()
    return {
        "total": total, "page": page, "size": size,
        "items": [{"id": r.id, "image_id": r.image_id, "detection_id": r.detection_id,
                   "status": r.status, "cls": r.cls, "is_disease": r.is_disease,
                   "confidence": float(r.confidence) if r.confidence else None,
                   "model_id": r.model_id, "prompt_version": r.prompt_version,
                   "latency_ms": r.latency_ms, "token_usage": r.token_usage,
                   "created_at": r.created_at.isoformat() if r.created_at else None}
                  for r in rows],
    }


@router.get("/hard_examples")
def list_hard_examples(annotate_status: str | None = None,
                       diff_type: str | None = None,
                       page: int = 1, size: int = 20,
                       db: Session = Depends(get_db),
                       user=Depends(require_perm("review:write"))):
    from app.models import HardExample
    q = db.query(HardExample)
    if annotate_status:
        q = q.filter(HardExample.annotate_status == annotate_status)
    if diff_type:
        q = q.filter(HardExample.diff_type == diff_type)
    total = q.count()
    rows = q.order_by(HardExample.id.desc()).offset((page - 1) * size).limit(size).all()
    return {
        "total": total, "page": page, "size": size,
        "items": [{"id": r.id, "detection_id": r.detection_id,
                   "vlm_cls": r.vlm_cls, "human_cls": r.human_cls,
                   "diff_type": r.diff_type, "annotate_status": r.annotate_status,
                   "created_at": r.created_at.isoformat() if r.created_at else None}
                  for r in rows],
    }


@router.post("/hard_examples")
def create_hard_example(body: HardExampleIn, request: Request,
                        db: Session = Depends(get_db),
                        user=Depends(require_perm("review:write"))):
    from app.services.params import number as param_number
    threshold = param_number(db, "hard_example_retrain_threshold") or settings.hard_example_retrain_threshold
    result = collect_hard_example(body.detection_id, body.human_cls, body.human_level,
                                  user.id, db, retrain_threshold=int(threshold))
    if result is None:
        raise HTTPException(404, "该检测无 VLM 判定记录，无法采集难例")
    db.commit()
    write_audit(db, user, "ai:hard_example", f"detection:{body.detection_id}", {
        "detection_id": body.detection_id, "collected": result.collected,
        "diff_type": result.diff_type, "retrain_ready": result.retrain_ready,
    }, request)
    return {"collected": result.collected, "diff_type": result.diff_type,
            "retrain_ready": result.retrain_ready, "retrain_count": result.retrain_count}


@router.patch("/hard_examples/{hard_example_id}/annotate")
def annotate_hard_example(hard_example_id: int, body: HardExampleAnnotateIn,
                          request: Request, db: Session = Depends(get_db),
                          user=Depends(require_perm("review:write"))):
    from app.models import HardExample
    from app.services.hard_example import annotate as annotate_hard_example_svc
    from app.services.params import number as param_number
    threshold = param_number(db, "hard_example_retrain_threshold") or settings.hard_example_retrain_threshold
    result = annotate_hard_example_svc(hard_example_id, body.human_cls, body.human_level,
                                       body.annotate_status, user.id, db,
                                       retrain_threshold=int(threshold))
    if result is None:
        raise HTTPException(404, "难例记录不存在")
    db.commit()
    write_audit(db, user, "ai:hard_example_annotate", f"hard_example:{hard_example_id}", {
        "hard_example_id": hard_example_id, "annotate_status": result.annotate_status,
        "retrain_ready": result.retrain_ready, "retrain_count": result.retrain_count,
    }, request)
    return {"annotated": result.annotated, "annotate_status": result.annotate_status,
            "retrain_ready": result.retrain_ready, "retrain_count": result.retrain_count}


@router.get("/screen/{job_id}/progress")
def screen_progress(job_id: int, db: Session = Depends(get_db),
                    user=Depends(get_current_user)):
    r = get_redis()
    if r is not None:
        try:
            raw = r.get(_key(f"vlm:progress:{job_id}"))
            if raw:
                return json.loads(raw)
        except Exception:
            pass
    from app.models import AiJudgement, VideoJobFrame
    frames = (db.query(VideoJobFrame)
              .filter(VideoJobFrame.job_id == job_id).count())
    judgements = (db.query(AiJudgement)
                  .filter(AiJudgement.image_id.in_(
                      db.query(VideoJobFrame.image_id).filter(VideoJobFrame.job_id == job_id)
                  )).all())
    if not judgements and frames == 0:
        raise HTTPException(404, "任务不存在或无判定记录")
    degraded_count = sum(1 for j in judgements if j.status == "degraded")
    status = "degraded" if degraded_count == len(judgements) and judgements else (
        "partial" if degraded_count > 0 else "completed")
    return {
        "job_id": job_id, "status": status,
        "sampled_count": len(judgements), "total_count": frames,
        "degraded_count": degraded_count,
        "cache_hit_count": None,
    }
