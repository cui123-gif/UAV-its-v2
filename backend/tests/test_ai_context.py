from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import Detection, Image, Task, WorkOrder
from app.services.ai_context import build_report_context


def test_report_context_is_real_bounded_and_uses_v2_level_meanings():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Task(id=1, code="TASK-AI-001", name="山区道路复核", status="completed", image_count=60))
    for idx in range(60):
        image_id = 1000 + idx
        detection_id = 2000 + idx
        db.add(Image(id=image_id, task_id=1, filename=f"frame-{idx}.jpg", storage_path=f"x/{idx}.jpg",
                     format="JPEG", size_bytes=10, detect_status="detected"))
        db.add(Detection(id=detection_id, image_id=image_id, task_id=1, cls="surface_damage",
                         conf=.8, level=(idx % 4) + 1, review_status="pending"))
        if idx < 25:
            db.add(WorkOrder(id=3000 + idx, code=f"WO-{idx:03}", title=f"处置 {idx}",
                             detection_id=detection_id, status="pending", priority="normal"))
    db.commit()

    context = build_report_context(db, 1)

    assert context["summary"]["task_code"] == "TASK-AI-001"
    assert len(context["detections"]) == 50
    assert len(context["orders"]) == 20
    assert context["truncated"] == {"detections": True, "orders": True}
    assert context["level_guide"] == {"I": "轻微", "II": "一般", "III": "严重", "IV": "危急"}


def test_report_context_rejects_unknown_task():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()

    try:
        build_report_context(db, 999)
    except LookupError as exc:
        assert "不存在" in str(exc)
    else:
        raise AssertionError("unknown task must fail")
