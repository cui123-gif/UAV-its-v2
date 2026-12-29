"""VLM 判定编排核心：ROI 裁剪 → 缓存查询 → prompt 组装 → VLM 调用 → JSON 校验 → 留痕 → 降级。

判定记录独立存储于 ai_judgements，不污染 detections 主表。
降级时绝不编造结论，一律标记 status=degraded/invalid/undecidable 转人工复核。
"""
import json
import logging
import time
from dataclasses import dataclass, field

from jsonschema import validate as jsonschema_validate
from jsonschema.exceptions import ValidationError as JsonSchemaError

from app.core.config import get_settings
from app.core.constants import LONG_TAIL_DEFAULTS, YOLO_TRAINED_CLASSES
from app.core.redis_client import _key, get_redis
from app.models import AiJudgement, AiJudgementCandidate, ModelVersion

from app.services.llm_client import LLMServiceError
from app.services.prompt_loader import render
from app.services.vlm_client import VLMClient

logger = logging.getLogger(__name__)

JUDGEMENT_SCHEMA = {
    "type": "object",
    "required": ["is_decidable"],
    "properties": {
        "is_decidable": {"type": "boolean"},
        "is_disease": {"type": ["boolean", "null"]},
        "cls": {"type": ["string", "null"], "maxLength": 30},
        "severity_hint": {"type": ["string", "null"], "maxLength": 50},
        "evidence": {"type": ["string", "null"], "maxLength": 500},
        "confidence": {"type": ["number", "null"], "minimum": 0, "maximum": 1},
    },
    "allOf": [
        {"if": {"properties": {"is_decidable": {"const": True}}},
         "then": {"required": ["is_disease", "cls", "confidence"]}}
    ],
}


def validate_judgement(raw: dict) -> bool:
    """Return True if raw dict conforms to JUDGEMENT_SCHEMA, False otherwise."""
    try:
        jsonschema_validate(raw, JUDGEMENT_SCHEMA)
        return True
    except JsonSchemaError:
        return False


@dataclass
class JudgementResult:
    status: str  # judged / undecidable / degraded / invalid
    is_decidable: bool = True
    is_disease: bool | None = None
    cls: str | None = None
    severity_hint: str | None = None
    evidence: str | None = None
    confidence: float | None = None
    model_id: str | None = None
    prompt_version: str | None = None
    latency_ms: int | None = None
    token_usage: int | None = None
    cache_hit: bool = False
    error: str | None = None


def _resolve_long_tail(db) -> list[str]:
    """Read long_tail_classes from active ModelVersion, fallback to defaults."""
    mv = db.query(ModelVersion).filter(ModelVersion.is_active == 1).first()
    if mv and mv.long_tail_classes:
        try:
            classes = json.loads(mv.long_tail_classes)
            if isinstance(classes, list) and classes:
                return [c for c in classes if c not in YOLO_TRAINED_CLASSES]
        except ValueError:
            pass
    return [c for c in LONG_TAIL_DEFAULTS if c not in YOLO_TRAINED_CLASSES]


def _cache_key(roi_checksum: str, prompt_version: str, model_id: str) -> str:
    return _key(f"vlm:judge:{roi_checksum}:{prompt_version}:{model_id}")


def judge(
    image_b64: str,
    roi_checksum: str,
    prompt_name: str,
    prompt_version: str,
    context: dict,
    db,
    candidate: AiJudgementCandidate | None = None,
    detection_id: int | None = None,
    image_id: int | None = None,
) -> JudgementResult:
    """Orchestrate one VLM judgement with caching, validation, and degradation."""
    settings = get_settings()
    model_id = settings.llm_vision_model
    candidates = _resolve_long_tail(db)

    # 1. Check Redis cache
    r = get_redis()
    cache_key = _cache_key(roi_checksum, prompt_version, model_id) if r else None
    if cache_key:
        try:
            cached = r.get(cache_key)
        except Exception:
            logger.warning("VLM 缓存读取失败 key=%s", cache_key, exc_info=True)
            cached = None
        if cached:
            try:
                data = json.loads(cached)
                result = JudgementResult(
                    status=data["status"],
                    is_decidable=data.get("is_decidable", True),
                    is_disease=data.get("is_disease"),
                    cls=data.get("cls"),
                    severity_hint=data.get("severity_hint"),
                    evidence=data.get("evidence"),
                    confidence=data.get("confidence"),
                    model_id=model_id,
                    prompt_version=prompt_version,
                    latency_ms=data.get("latency_ms"),
                    token_usage=data.get("token_usage"),
                    cache_hit=True,
                )

                return result
            except (ValueError, KeyError):
                pass  # cache corrupt, fall through to VLM

    # 2. VLM not configured → degrade
    if not settings.vlm_configured:
        result = JudgementResult(status="degraded", error="VLM 未配置")
        _persist(result, db, image_id, detection_id, candidate, model_id, prompt_version)
        return result

    # 3. Call VLM
    try:
        prompt = render(prompt_name, prompt_version, candidates, context)
        client = VLMClient()
        start = time.monotonic()
        raw = client.judge(image_b64, prompt)
        latency_ms = int((time.monotonic() - start) * 1000)
    except LLMServiceError as exc:
        status = "degraded" if exc.status_code in (503, 504) else "invalid"
        result = JudgementResult(status=status, model_id=model_id,
                                 prompt_version=prompt_version, error=exc.public_message)
        _persist(result, db, image_id, detection_id, candidate, model_id, prompt_version)
        return result

    # 4. Validate JSON schema
    if not validate_judgement(raw):
        result = JudgementResult(status="invalid", model_id=model_id,
                                 prompt_version=prompt_version, latency_ms=latency_ms,
                                 error="JSON schema 校验失败")
        _persist(result, db, image_id, detection_id, candidate, model_id, prompt_version)
        return result

    # 5. Build result
    is_decidable = raw.get("is_decidable", True)
    if not is_decidable:
        result = JudgementResult(
            status="undecidable", is_decidable=False,
            is_disease=raw.get("is_disease"), cls=raw.get("cls"),
            severity_hint=raw.get("severity_hint"), evidence=raw.get("evidence"),
            confidence=raw.get("confidence"), model_id=model_id,
            prompt_version=prompt_version, latency_ms=latency_ms,
        )
    else:
        result = JudgementResult(
            status="judged", is_decidable=True,
            is_disease=raw.get("is_disease"), cls=raw.get("cls"),
            severity_hint=raw.get("severity_hint"), evidence=raw.get("evidence"),
            confidence=raw.get("confidence"), model_id=model_id,
            prompt_version=prompt_version, latency_ms=latency_ms,
        )

    # 6. Write cache
    if cache_key:
        try:
            ttl = settings.vlm_cache_ttl_days * 86400
            r.setex(cache_key, ttl, json.dumps({
                "status": result.status, "is_decidable": result.is_decidable,
                "is_disease": result.is_disease, "cls": result.cls,
                "severity_hint": result.severity_hint, "evidence": result.evidence,
                "confidence": result.confidence, "latency_ms": result.latency_ms,
                "token_usage": result.token_usage,
            }))
        except Exception:
            logger.warning("VLM 缓存写入失败 key=%s", cache_key, exc_info=True)

    _persist(result, db, image_id, detection_id, candidate, model_id, prompt_version)
    return result


def _persist(result: JudgementResult, db, image_id, detection_id,
             candidate, model_id, prompt_version):
    """Write ai_judgements record (best-effort, never blocks on DB error)."""
    if image_id is None:
        return
    try:
        record = AiJudgement(
            image_id=image_id,
            detection_id=detection_id,
            candidate_id=candidate.id if candidate else None,
            model_id=model_id,
            prompt_version=prompt_version,
            is_disease=result.is_disease,
            cls=result.cls,
            severity_hint=result.severity_hint,
            evidence=result.evidence,
            confidence=result.confidence,
            is_decidable=result.is_decidable,
            status=result.status,
            latency_ms=result.latency_ms,
            token_usage=result.token_usage,
        )
        db.add(record)
        db.flush()
    except Exception:
        logger.warning("ai_judgements 持久化失败 image_id=%s", image_id, exc_info=True)
        db.rollback()