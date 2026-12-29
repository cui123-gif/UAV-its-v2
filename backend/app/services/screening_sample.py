"""长尾筛查抽帧选择器：从已落库 video_job_frames 二次选帧送 VLM。

不改动 YOLO 抽帧主流程，只消费已落库产出。
按 timestamp_ms 差值保证相邻候选帧间隔 ≥2s，关键帧（阳性帧/高等级）优先。
"""
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models import Detection, VideoJobFrame

HARD_MAX_FRAMES = 60


@dataclass
class ScreenCandidate:
    image_id: int
    frame_index: int
    timestamp_ms: int
    is_positive: bool
    max_level: int


def select_candidates(
    video_job_id: int,
    interval_seconds: float,
    max_frames: int,
    db: Session,
) -> list[ScreenCandidate]:
    """Select candidate frames for VLM long-tail screening.

    Raises ValueError if interval_seconds < 2.
    """
    if interval_seconds < 2.0:
        raise ValueError("抽帧间隔不能小于 2 秒")
    max_frames = min(max_frames, HARD_MAX_FRAMES)
    min_gap_ms = int(interval_seconds * 1000)

    frames = (
        db.query(VideoJobFrame)
        .filter(VideoJobFrame.job_id == video_job_id)
        .order_by(VideoJobFrame.frame_index)
        .all()
    )
    if not frames:
        return []

    positive_image_ids = {
        row[0] for row in
        db.query(Detection.image_id)
        .filter(Detection.image_id.in_([f.image_id for f in frames]))
        .distinct()
        .all()
    }
    level_map: dict[int, int] = {}
    if positive_image_ids:
        for img_id, max_lvl in (
            db.query(Detection.image_id, Detection.level)
            .filter(Detection.image_id.in_(positive_image_ids))
            .filter(Detection.level.isnot(None))
            .all()
        ):
            level_map[img_id] = max(level_map.get(img_id, 0), int(max_lvl or 0))

    enriched: list[ScreenCandidate] = []
    for f in frames:
        is_pos = f.image_id in positive_image_ids
        enriched.append(ScreenCandidate(
            image_id=f.image_id,
            frame_index=f.frame_index,
            timestamp_ms=int(f.timestamp_ms),
            is_positive=is_pos,
            max_level=level_map.get(f.image_id, 0),
        ))

    enriched.sort(key=lambda c: (not c.is_positive, -c.max_level, c.frame_index))

    selected: list[ScreenCandidate] = []
    last_ts: int | None = None
    for c in enriched:
        if last_ts is not None and abs(c.timestamp_ms - last_ts) < min_gap_ms:
            continue
        selected.append(c)
        last_ts = c.timestamp_ms
        if len(selected) >= max_frames:
            break

    selected.sort(key=lambda c: c.frame_index)
    return selected