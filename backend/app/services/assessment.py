"""D 类危害评估：规则引擎定级 + 知识库（RAG）生成成因与处置建议。

定级依据真实维度打分（severity 严重度 / extent 影响范围 / development 发展性 / urgency 紧迫性），
不调用外部大模型的场景下也能给出可复现结论；若已配置大模型 API 可在此扩展。
"""
import json

from app.core.constants import CLS_BASE_LEVEL, LEVELS
from app.services import rag

# 维度权重
WEIGHTS = {"severity": 0.35, "extent": 0.2, "development": 0.2, "urgency": 0.25}


def _dim_level(level: int) -> dict:
    """由危害等级推导各维度基线分（1~5）。"""
    base = {1: 1, 2: 2, 3: 4, 4: 5}.get(level, 2)
    return {
        "severity": base,
        "extent": max(1, base - 1),
        "development": max(1, base - 1),
        "urgency": base,
    }


def evaluate(detection) -> dict:
    """根据检测结果生成评估：等级、维度、风险指数、成因分析、处置建议。"""
    level = detection.level or CLS_BASE_LEVEL.get(detection.cls, 2)
    dim = _dim_level(level)

    conf = float(detection.conf) if detection.conf is not None else 0.5
    # 置信度高 -> 严重度上调一档（上限 5）
    if conf >= 0.85 and dim["severity"] < 5:
        dim["severity"] += 1

    risk = round(sum(dim[k] * w for k, w in WEIGHTS.items()) * 2, 2)  # 0~10

    cause, suggestion, est = rag.build_advice(detection.cls)
    if not cause:
        cause = f"类别 {detection.cls} 暂无知识库条目，需人工补充成因分析"
        suggestion = "建议由养护工程师现场核查后确定处置方案"

    return {
        "level": level,
        "dimensions": dim,
        "risk_index": risk,
        "cause_analysis": cause,
        "suggestion": suggestion,
        "est_cost": est,
        "level_name": LEVELS.get(level, {}).get("name", ""),
        "action": LEVELS.get(level, {}).get("action", ""),
    }


def apply_automatic_assessment(assessment, detection) -> None:
    """Keep rule-generated advice in sync with the current detection."""
    result = evaluate(detection)
    assessment.level = result["level"]
    assessment.dimensions = json.dumps(result["dimensions"], ensure_ascii=False)
    assessment.risk_index = result["risk_index"]
    assessment.cause_analysis = result["cause_analysis"]
    assessment.suggestion = result["suggestion"]
    assessment.est_cost = result["est_cost"]
    assessment.source = "auto"
    if detection.review_status != "modified":
        detection.level = result["level"]
