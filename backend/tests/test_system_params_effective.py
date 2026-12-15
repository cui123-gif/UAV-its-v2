"""系统参数必须真实驱动运行行为：写入校验、推理阈值、上传上限、建单门槛、日志保留期。

覆盖 params/catalog 的每一类消费者，防止再次出现"参数改了不生效"的假配置。
"""
import io
import json
from contextlib import nullcontext
from datetime import datetime, timedelta
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request

from app.api import orders, video_inspections
from app.api.orders import OrderIn
from app.db import Base
from app.models import AuditLog, Detection, Image, SysParam, Task, User
from app.services import log_retention, params, storage, video_inspection


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    sequence = {"value": 100}

    @event.listens_for(Session, "before_flush")
    def assign_ids(session, _ctx, _instances):
        for obj in session.new:
            if hasattr(obj, "id") and getattr(obj, "id", None) is None:
                sequence["value"] += 1
                obj.id = sequence["value"]

    with Session() as session:
        yield session


def put(db, key, value):
    row = db.get(SysParam, key)
    if row:
        row.param_value = value
    else:
        db.add(SysParam(param_key=key, param_value=value))
    db.commit()


def request(path="/orders"):
    return Request({"type": "http", "method": "POST", "path": path,
                    "headers": [], "client": ("127.0.0.1", 12345)})


# ---------------------------------------------------------------- 参数注册表
def test_every_param_declares_where_it_takes_effect():
    assert params.PARAM_SPECS
    for key, item in params.PARAM_SPECS.items():
        assert item["effect"], f"{key} 缺少生效说明"
        assert item["consumers"], f"{key} 缺少消费方"
        assert item["default"] == params.normalize(key, item["default"])


def test_default_params_covers_whole_registry_for_seed():
    assert set(params.default_params()) == set(params.PARAM_SPECS)
    for key, (value, description) in params.default_params().items():
        assert description == params.spec_of(key)["description"]
        assert value == params.normalize(key, value)


# ---------------------------------------------------------------- 写入校验
@pytest.mark.parametrize(("key", "raw", "reason"), [
    ("level_review_required", "7", "必须在 1级 ~ 4级 之间"),
    ("iou_threshold", "1.5", "必须在 0.05 ~ 0.95 之间"),
    ("image_max_mb", "0", "必须在 1MB ~ 1024MB 之间"),
    ("iou_threshold", "abc", "必须是小数"),
    ("image_max_mb", "12.5", "必须是整数"),
    ("conf_threshold", "", "不能为空"),
])
def test_normalize_rejects_illegal_values(key, raw, reason):
    with pytest.raises(ValueError) as exc:
        params.normalize(key, raw)
    assert reason in str(exc.value)


def test_normalize_rejects_params_not_wired_into_runtime():
    with pytest.raises(ValueError) as exc:
        params.normalize("legacy_flag", "on")
    assert "未接入运行逻辑" in str(exc.value)


def test_normalize_normalizes_within_range():
    assert params.normalize("level_review_required", " 4 ") == "4"
    assert params.normalize("iou_threshold", "0.5") == "0.5"


def test_number_returns_none_instead_of_guessing(db):
    assert params.number(db, "iou_threshold") is None          # 未落库
    put(db, "iou_threshold", "9.9")                            # 越界
    assert params.number(db, "iou_threshold") is None
    put(db, "iou_threshold", "0.35")
    assert params.number(db, "iou_threshold") == 0.35
    assert params.number(db, "not_a_param") is None            # 未登记


# ---------------------------------------------------------------- 推理阈值
def test_detect_thresholds_falls_back_to_registry_default(db):
    assert params.detect_thresholds(db) == (None, 0.45)


def test_conf_zero_keeps_model_per_class_thresholds(db):
    put(db, "conf_threshold", "0")
    assert params.detect_thresholds(db) == (None, 0.45)


def test_detect_thresholds_read_system_params(db):
    put(db, "conf_threshold", "0.6")
    put(db, "iou_threshold", "0.3")
    assert params.detect_thresholds(db) == (0.6, 0.3)


def test_request_thresholds_override_system_params(db):
    put(db, "conf_threshold", "0.6")
    put(db, "iou_threshold", "0.3")
    assert params.detect_thresholds(db, conf=0.2, iou=0.7) == (0.2, 0.7)


def test_image_detection_forwards_resolved_thresholds(db, monkeypatch):
    from app.api import detections as detections_api

    image = Image(filename="a.jpg", storage_path="202611/a.jpg", format="JPEG",
                  size_bytes=1024, checksum="sha-a")
    db.add(image)
    db.commit()
    seen = {}

    def detect_one(_db, row, conf, iou):
        seen["args"] = (row.id, conf, iou)
        return [{"id": 7}]

    monkeypatch.setattr(detections_api.detect_pipeline, "detect_one", detect_one)
    user = User(username="op01", password_hash="h", role="operator", status="active")
    db.add(user)
    db.commit()

    payload = detections_api.detect_image(image.id, request("/detect"), conf=0.6, iou=0.3,
                                          db=db, user=user)

    assert payload["conf"] == 0.6 and payload["iou"] == 0.3
    assert seen["args"] == (image.id, 0.6, 0.3)
    audit = db.query(AuditLog).filter(AuditLog.action == "detect:image").one()
    assert json.loads(audit.detail)["conf"] == 0.6


def test_image_detection_thresholds_default_to_system_params(db, monkeypatch):
    from app.api import detections as detections_api

    put(db, "iou_threshold", "0.3")
    image = Image(filename="b.jpg", storage_path="202611/b.jpg", format="JPEG",
                  size_bytes=1024, checksum="sha-b")
    user = User(username="op02", password_hash="h", role="operator", status="active")
    db.add_all([image, user])
    db.commit()
    seen = {}
    monkeypatch.setattr(detections_api.detect_pipeline, "detect_one",
                        lambda _db, row, conf, iou: seen.update(args=(conf, iou)) or [])
    monkeypatch.setattr(detections_api, "write_audit", lambda *a, **k: None)

    payload = detections_api.detect_image(image.id, request("/detect"), db=db, user=user)

    # 请求未带阈值时取参数；conf 默认 0 表示沿用模型逐类阈值，因此不下发覆盖值
    assert seen["args"] == (None, 0.3)
    assert payload["conf"] is None and payload["iou"] == 0.3


class FakeCapture:
    def __init__(self, frames):
        self.frames = frames

    def read(self):
        if self.frames <= 0:
            return False, None
        self.frames -= 1
        return True, np.zeros((8, 8, 3), dtype=np.uint8)


def test_single_frame_inference_receives_thresholds(tmp_path, monkeypatch):
    monkeypatch.setattr(video_inspection, "settings",
                        SimpleNamespace(video_private_path=tmp_path))
    seen = []

    def detector(_path, conf=None, iou=None):
        seen.append((conf, iou))
        return []

    frames = list(video_inspection._detected_frames(FakeCapture(2), detector, False, 0.6, 0.3))

    assert [index for index, *_ in frames] == [0, 1]
    assert seen == [(0.6, 0.3), (0.6, 0.3)]


def test_batched_inference_receives_thresholds(monkeypatch):
    seen = []

    def detect_jpegs(images, conf=None, iou=None, client=None):
        seen.append((len(images), conf, iou))
        return [[] for _ in images]

    monkeypatch.setattr(video_inspection, "ai_client", SimpleNamespace(
        video_client=lambda: nullcontext(), detect_jpegs=detect_jpegs))

    list(video_inspection._detected_frames(FakeCapture(5), None, True, 0.55, 0.25))

    assert seen == [(4, 0.55, 0.25), (1, 0.55, 0.25)]


# ---------------------------------------------------------------- 上传上限
def upload(name="a.jpg", data=b"x"):
    return UploadFile(filename=name, file=io.BytesIO(data))


def test_image_upload_limit_follows_system_param(db, monkeypatch):
    monkeypatch.setattr(params, "settings", SimpleNamespace(image_max_mb=50))
    put(db, "image_max_mb", "1")
    oversized = b"x" * (1024 * 1024 + 1)

    with pytest.raises(HTTPException) as exc:
        storage._validate(db, upload("a.jpg", oversized), oversized)

    assert exc.value.status_code == 413
    assert "image_max_mb" in exc.value.detail

    put(db, "image_max_mb", "2")
    assert storage._validate(db, upload("a.jpg", oversized), oversized) == "JPEG"


def test_image_upload_falls_back_to_env_when_param_missing(db, monkeypatch):
    monkeypatch.setattr(storage, "settings", SimpleNamespace(image_max_mb=1))
    oversized = b"x" * (1024 * 1024 + 1)

    with pytest.raises(HTTPException) as exc:
        storage._validate(db, upload("a.jpg", oversized), oversized)

    assert exc.value.status_code == 413
    assert "1MB" in exc.value.detail


def test_video_upload_uses_system_param_size_limit(db, monkeypatch):
    put(db, "video_max_mb", "640")
    recorded = {}
    monkeypatch.setattr(video_inspections.video_storage, "save_video_upload",
                        lambda file, code, max_mb=None: recorded.update(
                            {"max_mb": max_mb}) or SimpleNamespace(
                            filename=file.filename, storage_path="x.mp4", format="MP4",
                            size_bytes=1, checksum="sha"))
    monkeypatch.setattr(video_inspections, "submit_video_job", lambda _id: None)
    monkeypatch.setattr(video_inspections, "write_audit", lambda *a, **k: None)
    db.add_all([User(id=1, username="op", password_hash="h", role="operator", status="active"),
                Task(id=2, code="TASK-P", name="参数验证", status="running")])
    db.commit()

    video_inspections.upload_video(request(), upload("a.mp4"), 2, 2.0, db=db,
                                   user=db.get(User, 1))

    assert recorded["max_mb"] == 640


# ---------------------------------------------------------------- 建单门槛
def detection(db, level, review_status):
    row = Detection(image_id=9, cls="longitudinal_crack", category="A",
                    level=level, review_status=review_status)
    db.add(row)
    db.commit()
    return row.id


def order_link(db, detection_id):
    return orders._link_ids(db, OrderIn(title="处治坑槽", detection_id=detection_id))


def test_high_level_pending_detection_blocks_order_creation(db):
    did = detection(db, level=4, review_status="pending")

    with pytest.raises(HTTPException) as exc:
        order_link(db, did)

    assert exc.value.status_code == 409
    assert exc.value.detail["threshold"] == 3
    assert "人工复核" in exc.value.detail["message"]


def test_reviewed_high_level_detection_may_create_order(db):
    did = detection(db, level=4, review_status="confirmed")
    assert order_link(db, did)["detection_id"] == did


def test_low_level_pending_detection_may_create_order(db):
    did = detection(db, level=2, review_status="pending")
    assert order_link(db, did)["detection_id"] == did


def test_review_gate_threshold_is_configurable(db):
    put(db, "level_review_required", "4")
    assert order_link(db, detection(db, level=3, review_status="pending"))["detection_id"]
    with pytest.raises(HTTPException) as exc:
        order_link(db, detection(db, level=4, review_status="pending"))
    assert exc.value.detail["threshold"] == 4


def test_unassessed_detection_is_not_blocked_by_review_gate(db):
    did = detection(db, level=None, review_status="pending")
    assert order_link(db, did)["detection_id"] == did


# ---------------------------------------------------------------- 日志保留期
def _month_index(moment: datetime) -> int:
    return moment.year * 12 + moment.month - 1


def test_retention_cutoff_uses_system_param(db):
    put(db, "log_retention_months", "3")

    cutoff, months = log_retention.retention_cutoff(db)
    moment = datetime.strptime(cutoff, "%Y-%m-%d %H:%M:%S")

    assert months == 3
    assert (moment.day, cutoff.endswith("00:00:00")) == (1, True)
    assert _month_index(moment) + 3 == _month_index(datetime.now())


def test_retention_cutoff_falls_back_when_param_illegal(db):
    put(db, "log_retention_months", "0")

    _cutoff, months = log_retention.retention_cutoff(db)

    assert months == int(params.spec_of("log_retention_months")["default"])


def test_purge_expired_deletes_only_out_of_retention_logs(db):
    now = datetime.now()
    db.add_all([
        AuditLog(action="login", created_at=(now - timedelta(days=400)).strftime("%Y-%m-%d %H:%M:%S")),
        AuditLog(action="login", created_at=(now - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")),
        AuditLog(action="login", created_at=None),
    ])
    db.commit()

    result = log_retention.purge_expired(db, months=6)

    assert result["deleted"] == 1
    assert result["months"] == 6
    assert db.query(AuditLog).count() == 2


def test_purge_window_follows_param_without_explicit_months(db):
    now = datetime.now()
    put(db, "log_retention_months", "12")
    db.add_all([
        AuditLog(action="login", created_at=(now - timedelta(days=400)).strftime("%Y-%m-%d %H:%M:%S")),
        AuditLog(action="login", created_at=(now - timedelta(days=200)).strftime("%Y-%m-%d %H:%M:%S")),
    ])
    db.commit()

    result = log_retention.purge_expired(db)

    assert result["deleted"] == 1
    assert [row.created_at for row in db.query(AuditLog).all()] == [
        (now - timedelta(days=200)).strftime("%Y-%m-%d %H:%M:%S")]


# ---------------------------------------------------------------- 参数台账
def test_catalog_reports_effective_value_and_its_source(db, monkeypatch):
    monkeypatch.setattr(params, "settings", SimpleNamespace(
        image_max_mb=50, video_max_mb=1024,
        vlm_screen_max_frames=60, vlm_screen_interval_seconds=2.0,
        vlm_review_conf_min=0.25, vlm_review_conf_max=0.5,
        vlm_cache_ttl_days=7, hard_example_retrain_threshold=50,
    ))

    by_key = {row["param_key"]: row for row in params.catalog(db)}

    assert by_key["image_max_mb"]["value_source"] == "环境变量回退（IMAGE_MAX_MB）"
    assert by_key["image_max_mb"]["effective_value"] == "50"
    assert by_key["conf_threshold"]["value_source"] == "默认值"
    assert by_key["conf_threshold"]["effective_value"] == "0"
    assert by_key["iou_threshold"]["effect"] and by_key["iou_threshold"]["consumers"]

    put(db, "image_max_mb", "12")
    refreshed = {row["param_key"]: row for row in params.catalog(db)}["image_max_mb"]
    assert (refreshed["effective_value"], refreshed["value_source"]) == ("12", "系统参数")


def test_catalog_keeps_legacy_params_visible_as_unwired(db):
    db.add(SysParam(param_key="legacy_flag", param_value="on"))
    db.commit()

    legacy = next(row for row in params.catalog(db) if row["param_key"] == "legacy_flag")

    assert legacy["param_value"] == "on"
    assert legacy["value_source"].startswith("未接入运行逻辑")
