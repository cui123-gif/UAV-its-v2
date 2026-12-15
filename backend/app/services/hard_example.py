"""难例池采集：比对人工复核结论与 VLM 判定，差异入 hard_examples 反哺重训。

仅采集已确认人工复核结论与 VLM 判定的差异，未确认不入池。
"""
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models import AiJudgement, HardExample


@dataclass
class CollectResult:
    collected: bool
    diff_type: str | None = None
    retrain_ready: bool = False
    retrain_count: int = 0


@dataclass
class AnnotateResult:
    annotated: bool
    annotate_status: str
    retrain_ready: bool = False
    retrain_count: int = 0


def annotate(
    hard_example_id: int,
    human_cls: str | None,
    human_level: int | None,
    annotate_status: str,
    reviewer_id: int,
    db: Session,
    retrain_threshold: int = 50,
) -> AnnotateResult | None:
    """Confirm or skip a hard example's human annotation, then re-evaluate retrain readiness.

    Returns None if the hard example does not exist.
    """
    record = db.get(HardExample, hard_example_id)
    if record is None:
        return None

    if human_cls is not None:
        record.human_cls = human_cls
    if human_level is not None:
        record.human_level = human_level
    record.annotate_status = annotate_status
    record.reviewer_id = reviewer_id
    db.flush()

    retrain_count = (
        db.query(HardExample)
        .filter(HardExample.diff_type == record.diff_type)
        .filter(HardExample.annotate_status == "annotated")
        .count()
    )
    retrain_ready = retrain_count >= retrain_threshold
    return AnnotateResult(
        annotated=annotate_status == "annotated",
        annotate_status=annotate_status,
        retrain_ready=retrain_ready,
        retrain_count=retrain_count,
    )


def collect(
    detection_id: int,
    human_cls: str | None,
    human_level: int | None,
    reviewer_id: int | None,
    db: Session,
    retrain_threshold: int = 50,
) -> CollectResult | None:
    """Compare VLM judgement with human review conclusion; write hard_examples on diff.

    Returns None if no VLM judgement exists for this detection.
    Returns CollectResult(collected=False) if no diff found.
    """
    judgement = (
        db.query(AiJudgement)
        .filter(AiJudgement.detection_id == detection_id)
        .filter(AiJudgement.status == "judged")
        .order_by(AiJudgement.created_at.desc())
        .first()
    )
    if judgement is None:
        return None

    vlm_cls = judgement.cls
    vlm_level = _severity_to_level(judgement.severity_hint)

    diff_type = _classify_diff(judgement.is_decidable, vlm_cls, vlm_level,
                               human_cls, human_level)
    if diff_type is None:
        return CollectResult(collected=False)

    record = HardExample(
        detection_id=detection_id,
        vlm_judgement_id=judgement.id,
        vlm_cls=vlm_cls,
        vlm_level=vlm_level,
        human_cls=human_cls,
        human_level=human_level,
        diff_type=diff_type,
        annotate_status="pending",
        reviewer_id=reviewer_id,
    )
    db.add(record)
    db.flush()

    retrain_count = (
        db.query(HardExample)
        .filter(HardExample.diff_type == diff_type)
        .filter(HardExample.annotate_status == "annotated")
        .count()
    )
    retrain_ready = retrain_count >= retrain_threshold
    return CollectResult(collected=True, diff_type=diff_type,
                         retrain_ready=retrain_ready, retrain_count=retrain_count)


def _severity_to_level(severity_hint: str | None) -> int | None:
    if not severity_hint:
        return None
    mapping = {"轻微": 1, "一般": 2, "严重": 3, "危急": 4}
    return mapping.get(severity_hint)


def _classify_diff(
    is_decidable: bool,
    vlm_cls: str | None,
    vlm_level: int | None,
    human_cls: str | None,
    human_level: int | None,
) -> str | None:
    if not is_decidable:
        return "decidability_diff"
    if vlm_cls != human_cls:
        return "class_diff"
    if vlm_level is not None and human_level is not None and vlm_level != human_level:
        return "level_diff"
    return None