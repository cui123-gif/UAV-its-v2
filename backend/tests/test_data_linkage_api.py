"""全局数据联动：视频巡检时段、检测深链、工单上下游与任务统计。

联动字段全部来自库内真实关联（VideoJobFrame / Task / Road / FlightRoute / Assessment /
WorkOrder），空关联返回 None，不做任何估算。
"""
import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import dashboard, assessments, base, detections, maintenance, orders, report, reviews, tasks, video_inspections
from app.core.deps import get_current_user
from app.db import Base, get_db
from app.models import (
    Assessment, Detection, Device, FlightRoute, Image, OrderEvent, Review, Road, Task, User,
    VideoInspectionJob, VideoJobFrame, WorkOrder,
)
from app.services import geo

RAW_WAYPOINTS = [
    {"lat": 25.04, "lng": 102.71, "action": "transit"},
    {"lat": 25.04, "lng": 102.75, "action": "photo", "dwell_s": 6},
    {"lat": 25.08, "lng": 102.75, "action": "home"},
]


def build_client(role="admin"):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    sequence = {"value": 500}

    @event.listens_for(Session, "before_flush")
    def assign_ids(session, _ctx, _instances):
        for obj in session.new:
            if hasattr(obj, "id") and getattr(obj, "id", None) is None:
                sequence["value"] += 1
                obj.id = sequence["value"]

    db = Session()
    waypoints = geo.annotate_waypoints(geo.clean_waypoints(RAW_WAYPOINTS, 80))
    metrics = geo.derive_metrics(waypoints, 8.0)
    db.add_all([
        Road(id=1, code="G85", name="渝昆高速 K12+300-K18+000", region="云南", length_km=5.7),
        Road(id=4, code="G60", name="沪昆高速 K1+000-K3+000", region="贵州", length_km=2.0),
        Device(id=3, code="DJI-01", name="M30T 一号机"),
        FlightRoute(id=2, code="R-001", name="K12 上行巡检", road_id=1, altitude_m=80,
                    speed_ms=8.0, waypoints=json.dumps(waypoints, ensure_ascii=False), **metrics),
        User(id=8, username="op01", password_hash="x", real_name="赵飞手", role="operator"),
        User(id=9, username="mgr01", password_hash="x", real_name="钱主管", role="manager",
             org="养护科"),
        Task(id=10, code="T20260101001", name="K12 常规巡检", status="completed", road_id=1,
             route_id=2, device_id=3, operator_id=9, total_waypoints=3, progress_percent=100,
             image_count=4),
        Task(id=11, code="T20260101002", name="K1 常规巡检", status="completed", road_id=4,
             image_count=1),
    ])
    frames = [
        (30, 0, 0, [{"id": 100, "cls": "surface_damage", "conf": 0.90, "level": 2,
                     "review": "pending"}]),
        (31, 50, 2000, [{"id": 101, "cls": "longitudinal_crack", "conf": 0.80, "level": 3,
                         "review": "confirmed"},
                        {"id": 102, "cls": "surface_damage", "conf": 0.70, "level": 1,
                         "review": "rejected"}]),
        (32, 100, 4000, [{"id": 103, "cls": "pothole", "conf": 0.95, "level": 4,
                          "review": "confirmed"}]),
        (33, 300, 12000, [{"id": 104, "cls": "surface_damage", "conf": 0.60, "level": 2,
                           "review": "pending"}]),
    ]
    for image_id, frame_index, timestamp_ms, items in frames:
        db.add(Image(id=image_id, task_id=10, filename=f"frame{image_id}.jpg",
                     storage_path=f"T10/frame{image_id}.jpg", format="JPEG", size_bytes=10,
                     width=100, height=80, detect_status="detected"))
        db.add(VideoJobFrame(id=400 + image_id, job_id=20, image_id=image_id,
                             frame_index=frame_index, timestamp_ms=timestamp_ms))
        for item in items:
            db.add(Detection(id=item["id"], image_id=image_id, task_id=10,
                             cls=item["cls"], conf=item["conf"], level=item["level"],
                             review_status=item["review"], bbox_x=0.1, bbox_y=0.2,
                             bbox_w=0.3, bbox_h=0.2))
    db.add(Image(id=34, task_id=11, filename="frame34.jpg", storage_path="T11/frame34.jpg",
                 format="JPEG", size_bytes=10, width=100, height=80, detect_status="detected"))
    db.add(Detection(id=105, image_id=34, task_id=11, cls="pothole", conf=0.88, level=3,
                     review_status="pending", bbox_x=0.1, bbox_y=0.1, bbox_w=0.2, bbox_h=0.2))
    db.add(VideoInspectionJob(id=20, task_id=10, uploader_id=8, filename="flight.mp4",
                              storage_path="T10/flight.mp4", video_format="MP4", size_bytes=2048,
                              checksum="sha-flight", status="completed", progress_percent=100,
                              sample_interval_seconds=2.0, total_frames=400, sampled_frames=10,
                              positive_frames=4, detection_count=5, result_image_ids="[30,31,32,33]"))
    db.add(Assessment(id=200, detection_id=103, level=4, risk_index=88.5,
                      dimensions=json.dumps({"severity": 4, "extent": 3}),
                      suggestion="立即铣刨重铺", est_cost=12000, source="auto"))
    db.add(Review(id=201, detection_id=101, reviewer_id=9, action="confirm",
                  before_value=json.dumps({"review_status": "pending"}),
                  after_value=json.dumps({"review_status": "confirmed"}), comment="现场确认"))
    db.add(WorkOrder(id=300, code="WO20260101001", title="K12+4.0 坑槽修补", detection_id=103,
                     assessment_id=200, priority="urgent", status="pending", creator_id=9,
                     assignee_id=8, est_cost=12000))
    db.commit()

    user = SimpleNamespace(id=9, username="mgr01", real_name="钱主管", role=role, status="active",
                           must_change_password=False)
    app = FastAPI()
    for module in (dashboard, assessments, base, tasks, detections, maintenance, orders, report, reviews, video_inspections):
        app.include_router(module.router, prefix="/api")
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app), db


def test_report_download_uses_a_browser_safe_filename():
    client, _db = build_client(role="decision")
    response = client.get("/api/report/export?task_id=10")
    assert response.status_code == 200
    assert "filename*=UTF-8''%E5%B7%A1%E6%A3%80%E6%8A%A5%E5%91%8A_" in response.headers["Content-Disposition"]
    assert response.content.startswith(b"PK")


def test_review_accepts_boxes_on_the_image_boundary():
    client, db = build_client(role="reviewer")
    row = db.get(Detection, 100)
    row.bbox_x = 0
    row.bbox_y = 0
    db.commit()
    db.refresh(row)
    response = client.post("/api/reviews", json={"detection_id": 100, "action": "confirm"})
    assert response.status_code == 200
    assert response.json()["before_value"]["bbox"][:2] == [0.0, 0.0]


def test_review_requires_rejection_reason_and_rejects_out_of_bounds_corrections():
    client, db = build_client(role="reviewer")
    assert client.post("/api/reviews", json={
        "detection_id": 100, "action": "reject", "comment": "   ",
    }).status_code == 400
    assert client.post("/api/reviews", json={
        "detection_id": 100, "action": "modify", "bbox": [0.9, 0.1, 0.2, 0.2], "comment": "框选修正",
    }).status_code == 400
    assert db.get(Detection, 100).review_status == "pending"
    assert db.query(Review).filter_by(detection_id=100).count() == 0


def test_review_queue_keeps_large_backlogs_reachable_with_video_context():
    client, db = build_client(role="reviewer")
    db.add_all(Detection(id=1000 + index, image_id=30, task_id=10, cls="rock",
                         level=4, review_status="pending") for index in range(205))
    db.commit()

    page = client.get("/api/reviews/queue", params={"task_id": 10, "page": 11, "page_size": 20}).json()
    assert page["total"] == 207
    assert len(page["items"]) == 7
    assert page["items"][0]["id"] == 1004
    assert page["items"][0]["video_job_id"] == 20
    assert page["items"][0]["road_name"] == "渝昆高速 K12+300-K18+000"
    assert page["items"][0]["bbox_abs"] is None
    assert len(client.get("/api/reviews/queue", params={"task_id": 10}).json()) == 200


def test_review_correction_respects_an_existing_manual_assessment():
    client, db = build_client(role="reviewer")
    manual = Assessment(id=202, detection_id=100, level=2, source="manual", suggestion="人工定案")
    db.add(manual)
    db.commit()
    corrected = client.post("/api/reviews", json={
        "detection_id": 100, "action": "modify", "cls": "rock", "level": 4, "comment": "核查类别",
    })
    assert corrected.status_code == 200
    db.refresh(manual)
    assert (manual.level, manual.source, manual.suggestion) == (2, "manual", "人工定案")


def test_video_detail_groups_positive_frames_into_time_segments():
    client, _db = build_client()

    payload = client.get("/api/video-inspections/20").json()

    assert payload["task_code"] == "T20260101001"
    assert payload["road_name"] == "渝昆高速 K12+300-K18+000"
    assert payload["route_name"] == "K12 上行巡检"
    assert payload["route_waypoint_count"] == 3
    assert payload["uploader_name"] == "赵飞手"
    assert payload["has_annotated_video"] is False          # 输出视频文件不存在
    assert payload["annotated_video_url"] is None
    assert [segment["seq"] for segment in payload["segments"]] == [1, 2]
    first, second = payload["segments"]
    assert (first["start_ms"], first["end_ms"], first["duration_ms"]) == (0, 4000, 4000)
    assert (first["start_frame"], first["end_frame"], first["frame_count"]) == (0, 100, 3)
    assert first["detection_count"] == 4 and first["max_level"] == 4
    assert first["review_status"] == "mixed" and first["order_count"] == 1
    assert first["image_ids"] == [30, 31, 32]
    assert [item["cls"] for item in first["classes"]] == [
        "surface_damage", "longitudinal_crack", "pothole"]
    assert first["classes"][0]["count"] == 2
    assert first["classes"][0]["cls_name"] == "路面损坏"
    assert (second["start_ms"], second["end_ms"], second["frame_count"]) == (12000, 12000, 1)
    assert second["review_status"] == "pending" and second["order_count"] == 0
    assert payload["review_summary"] == {
        "total": 5, "pending": 2, "draft": 0, "returned": 0, "confirmed": 2, "modified": 0, "rejected": 1,
        "false_positive": 0, "assessment_count": 1, "order_count": 1}
    assert payload["class_summary"][0] == {"cls": "surface_damage", "cls_name": "路面损坏",
                                          "count": 3}
    assert payload["task"]["code"] == "T20260101001"
    assert payload["road"]["id"] == 1 and payload["route"]["id"] == 2
    assert payload["route"]["distance_km"] == pytest.approx(8.48, abs=0.01)


def test_video_detail_results_carry_bbox_and_image_for_navigation():
    client, _db = build_client()

    results = client.get("/api/video-inspections/20").json()["results"]

    assert len(results) == 4
    assert [row["timestamp_ms"] for row in results] == [0, 2000, 4000, 12000]
    assert results[0]["image"]["id"] == 30
    assert results[0]["detections"][0]["cls_name"] == "路面损坏"
    assert results[0]["detections"][0]["bbox_abs"] == [10, 16, 30, 16]


def test_video_list_exposes_context_and_filters_by_road_route_device():
    client, db = build_client()
    db.add(VideoInspectionJob(id=21, task_id=11, filename="other.mp4",
                              storage_path="T11/other.mp4", video_format="MP4", size_bytes=10,
                              checksum="sha-other", status="queued", sample_interval_seconds=2.0))
    db.commit()

    listed = client.get("/api/video-inspections").json()
    by_road4 = client.get("/api/video-inspections", params={"road_id": 4}).json()
    by_route = client.get("/api/video-inspections", params={"route_id": 2}).json()
    by_device = client.get("/api/video-inspections", params={"device_id": 3}).json()
    unknown_route = client.get("/api/video-inspections", params={"task_id": 10, "status": "failed"})

    assert [job["id"] for job in listed] == [21, 20]
    assert [job["id"] for job in by_road4] == [21]
    assert by_road4[0]["road_name"] == "沪昆高速 K1+000-K3+000"
    assert by_road4[0]["route_name"] is None and by_road4[0]["task_code"] == "T20260101002"
    assert [job["id"] for job in by_route] == [20]
    assert [job["id"] for job in by_device] == [20]
    assert unknown_route.json() == []


def test_processing_job_reports_elapsed_and_eta():
    client, db = build_client()
    job = db.get(VideoInspectionJob, 20)
    job.status, job.progress_percent = "processing", 25
    job.started_at, job.finished_at = datetime.now() - timedelta(seconds=40), None
    db.commit()

    payload = client.get("/api/video-inspections/20").json()

    assert payload["elapsed_seconds"] == pytest.approx(40.0, abs=1.5)
    assert payload["eta_seconds"] == pytest.approx(120.0, abs=6.0)


def test_completed_job_eta_is_absent_but_elapsed_kept():
    client, db = build_client()
    job = db.get(VideoInspectionJob, 20)
    job.started_at = datetime(2026, 1, 1, 8, 0, 0)
    job.finished_at = datetime(2026, 1, 1, 8, 4, 0)
    db.commit()

    payload = client.get("/api/video-inspections/20").json()

    assert payload["elapsed_seconds"] == 240.0
    assert payload["eta_seconds"] is None


def test_detections_deep_link_by_video_job_road_and_image():
    client, _db = build_client()

    by_job = client.get("/api/detections", params={"job_id": 20}).json()
    by_road1 = client.get("/api/detections", params={"road_id": 1}).json()
    by_road4 = client.get("/api/detections", params={"road_id": 4}).json()
    by_route = client.get("/api/detections", params={"route_id": 2}).json()
    by_image = client.get("/api/detections", params={"image_id": 31}).json()
    missing_job = client.get("/api/detections", params={"job_id": 999})

    assert [row["cls"] for row in by_road4] == ["pothole"]
    assert {row["id"] for row in by_job} == {100, 101, 102, 103, 104}
    assert {row["id"] for row in by_road1} == {100, 101, 102, 103, 104}
    assert {row["id"] for row in by_route} == {100, 101, 102, 103, 104}
    assert [row["id"] for row in by_image] == [101, 102]
    assert missing_job.status_code == 404
    row = next(item for item in by_job if item["id"] == 100)
    assert row["task_code"] == "T20260101001"
    assert row["road_name"] == "渝昆高速 K12+300-K18+000"
    assert row["route_name"] == "K12 上行巡检" and row["video_job_id"] == 20
    assert row["video_filename"] == "flight.mp4"
    assert row["image"]["id"] == 30 and row["timestamp_ms"] == 0 and row["frame_index"] == 0
    assert row["cls_name"] == "路面损坏" and row["category"] is None


def test_detection_confidence_sort_and_filter_combine_with_video_scope():
    client, _db = build_client()

    response = client.get("/api/detections", params={
        "job_id": 20, "min_conf": 0.7, "max_conf": 0.90, "sort": "confidence_asc",
    })

    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == [102, 101, 100]
    assert client.get("/api/detections", params={"min_conf": 1.1}).status_code == 422
    assert client.get("/api/detections", params={"min_conf": 0.8, "max_conf": 0.2}).status_code == 400


def test_image_detection_forwards_valid_confidence_threshold(monkeypatch):
    client, _db = build_client()
    calls = []

    def detect_one(_db, image, conf, iou):
        calls.append((image.id, conf, iou))
        return []

    monkeypatch.setattr(detections.detect_pipeline, "detect_one", detect_one)
    endpoint = "/api/detections/detect/image/34"
    assert client.post(endpoint, params={"conf": -0.1}).status_code == 422
    assert client.post(endpoint, params={"conf": 0.25}).status_code == 200
    assert calls == [(34, 0.25, 0.45)]


def test_detection_payload_links_assessment_and_order_counts():
    client, _db = build_client()

    rows = {row["id"]: row for row in client.get("/api/detections").json()}

    assert rows[103]["assessment_id"] == 200 and rows[103]["risk_index"] == 88.5
    assert rows[103]["order_count"] == 1
    assert rows[100]["assessment_id"] is None and rows[100]["order_count"] == 0
    assert rows[105]["road_id"] == 4 and rows[105]["route_id"] is None
    assert rows[105]["video_job_id"] is None and rows[105]["timestamp_ms"] is None


def test_detection_detail_embeds_reviews_assessment_and_orders():
    client, _db = build_client()

    detail = client.get("/api/detections/101").json()
    missing = client.get("/api/detections/999")

    assert detail["id"] == 101 and detail["cls_name"] == "纵向裂缝"
    assert detail["reviews"][0]["action"] == "confirm"
    assert detail["reviews"][0]["after_value"]["review_status"] == "confirmed"
    assert detail["assessment"] is None and detail["orders"] == []
    assert missing.status_code == 404


def test_segment_gap_boundary_keeps_frames_in_one_segment():
    from app.services.video_inspection import build_segments
    job = VideoInspectionJob(id=20, task_id=10, filename="f.mp4", storage_path="f.mp4",
                             video_format="MP4", size_bytes=1, checksum="c", status="completed",
                             sample_interval_seconds=2.0)
    frames = [VideoJobFrame(id=i, job_id=20, image_id=i, frame_index=i * 50,
                            timestamp_ms=timestamp)
              for i, timestamp in enumerate((0, 6000, 12000))]
    by_image = {frame.image_id: [SimpleNamespace(
        id=frame.image_id, cls="pothole", conf=0.5, level=2, review_status="pending")]
        for frame in frames}

    segments = build_segments(job, frames, by_image, set())

    assert len(segments) == 1                     # 间隔恰等于 6000 ms 阈值仍属同段
    assert segments[0]["start_ms"] == 0 and segments[0]["end_ms"] == 12000
    assert segments[0]["frame_count"] == 3 and segments[0]["detection_count"] == 3
    assert segments[0]["review_status"] == "pending"


def test_segment_splits_on_long_gap_and_skips_clean_frames():
    from app.services.video_inspection import build_segments
    job = VideoInspectionJob(id=20, task_id=10, filename="f.mp4", storage_path="f.mp4",
                             video_format="MP4", size_bytes=1, checksum="c", status="completed",
                             sample_interval_seconds=2.0)
    layout = ((1, 0, 0), (2, 50, 2000), (3, 300, 12000), (4, 350, 14000))
    frames = [VideoJobFrame(id=image_id, job_id=20, image_id=image_id, frame_index=frame_index,
                            timestamp_ms=timestamp)
              for image_id, frame_index, timestamp in layout]
    by_image = {
        1: [SimpleNamespace(id=11, cls="pothole", conf=0.4, level=None, review_status="confirmed")],
        2: [SimpleNamespace(id=12, cls="surface_damage", conf=None, level=3,
                            review_status="confirmed")],
        3: [],                                    # 无病害帧不进入任何时段
        4: [SimpleNamespace(id=13, cls="pothole", conf=0.9, level=2, review_status="pending")],
    }

    segments = build_segments(job, frames, by_image, {11, 12})

    assert [(s["seq"], s["start_ms"], s["end_ms"], s["frame_count"]) for s in segments] == [
        (1, 0, 2000, 2), (2, 14000, 14000, 1)]
    assert segments[0]["image_ids"] == [1, 2] and segments[0]["end_frame"] == 50
    assert segments[0]["max_level"] == 3 and segments[0]["order_count"] == 2
    assert segments[0]["review_status"] == "confirmed"
    assert segments[0]["classes"][0]["cls"] == "pothole"
    assert segments[0]["classes"][0]["max_conf"] == 0.4
    assert segments[0]["classes"][1]["max_conf"] is None
    assert segments[1]["review_status"] == "pending" and segments[1]["max_level"] == 2
    assert segments[1]["order_count"] == 0 and segments[1]["duration_ms"] == 0
    assert build_segments(job, [], {}, set()) == []


def test_order_create_backfills_assessment_from_detection():
    client, _db = build_client(role="decision")

    payload = client.post("/api/orders", json={"title": "  K12 裂缝灌缝 ", "detection_id": 101,
                                               "priority": "high", "deadline": "2026-02-01"}).json()

    assert payload["title"] == "K12 裂缝灌缝"
    assert payload["detection_id"] == 101 and payload["assessment_id"] is None
    assert payload["task_code"] == "T20260101001"
    assert payload["road_name"] == "渝昆高速 K12+300-K18+000"
    assert payload["video_job_id"] == 20 and payload["timestamp_ms"] == 2000
    assert payload["detection_cls_name"] == "纵向裂缝" and payload["detection_level"] == 3
    assert payload["creator_name"] == "钱主管" and payload["assignee_name"] is None
    assert payload["review_status"] == "confirmed"


def test_order_create_derives_detection_from_assessment():
    client, _db = build_client(role="decision")

    payload = client.post("/api/orders", json={"title": "坑槽处治", "assessment_id": 200}).json()

    assert payload["detection_id"] == 103 and payload["assessment_id"] == 200
    assert payload["detection_cls_name"] == "坑槽" and payload["risk_index"] == 88.5
    assert payload["assessment_level"] == 4 and payload["suggestion"] == "立即铣刨重铺"
    assert payload["image_id"] == 32 and payload["timestamp_ms"] == 4000


def test_order_create_validates_links_and_fields():
    client, db = build_client(role="decision")

    unknown_assessment = client.post("/api/orders", json={"title": "x", "assessment_id": 999})
    mismatched = client.post("/api/orders", json={"title": "x", "detection_id": 101,
                                                  "assessment_id": 200})
    unknown_detection = client.post("/api/orders", json={"title": "x", "detection_id": 999})
    blank_title = client.post("/api/orders", json={"title": "   "})
    bad_priority = client.post("/api/orders", json={"title": "x", "priority": "asap"})
    bad_deadline = client.post("/api/orders", json={"title": "x", "deadline": "2026/02-01"})
    negative_cost = client.post("/api/orders", json={"title": "x", "est_cost": -1})

    assert unknown_assessment.status_code == 400 and "评估" in unknown_assessment.text
    assert mismatched.status_code == 400 and "不属于" in mismatched.text
    assert unknown_detection.status_code == 404
    assert blank_title.status_code == 400
    assert bad_priority.status_code == 400 and "normal" in bad_priority.text
    assert bad_deadline.status_code == 400 and "YYYY-MM-DD" in bad_deadline.text
    assert negative_cost.status_code == 400
    assert db.query(WorkOrder).count() == 1


def test_order_list_and_detail_expose_disease_location():
    client, _db = build_client()

    by_road = client.get("/api/orders", params={"road_id": 1}).json()
    by_route = client.get("/api/orders", params={"route_id": 2}).json()
    by_task = client.get("/api/orders", params={"task_id": 11}).json()
    by_detection = client.get("/api/orders", params={"detection_id": 103}).json()
    mine = client.get("/api/orders", params={"mine": True}).json()
    detail = client.get("/api/orders/300").json()

    assert [row["id"] for row in by_road] == [300] and [row["id"] for row in by_route] == [300]
    assert by_task == [] and [row["id"] for row in by_detection] == [300]
    assert mine == []                                   # 300 的派单人是 8，当前用户 9
    assert detail["road_name"] == "渝昆高速 K12+300-K18+000"
    assert detail["detection"]["bbox"] and detail["detection"]["image"]["id"] == 32
    assert detail["assessment"]["risk_index"] == 88.5
    assert detail["events"] == []


def test_order_action_returns_linked_payload():
    client, db = build_client(role="decision")
    db.add(OrderEvent(id=400, order_id=300, event="created", actor_id=9,
                      actor_name="钱主管", note="工单创建", created_at=datetime.now()))
    db.commit()

    payload = client.post("/api/orders/300/action", json={"action": "approved",
                                                          "note": "同意处治"}).json()

    assert payload["status"] == "approved"
    assert payload["task_code"] == "T20260101001" and payload["detection_cls_name"] == "坑槽"
    assert client.post("/api/orders/300/action", json={"action": "done"}).status_code == 409


def test_task_detail_aggregates_route_video_and_review_stats():
    client, _db = build_client()

    payload = client.get("/api/tasks/10").json()

    assert payload["road_name"] == "渝昆高速 K12+300-K18+000"
    assert payload["route"]["waypoint_count"] == 3
    assert payload["route_name"] == "K12 上行巡检"
    assert payload["device_name"] == "M30T 一号机" and payload["operator_name"] == "钱主管"
    assert payload["stats"] == {
        "image_count": 4, "detection_count": 5, "pending_review": 2, "confirmed": 2,
        "rejected": 1, "assessment_count": 1, "order_count": 1, "open_order_count": 1,
            "cycle_status": "review",
        "closed_loop": False,
        "level_counts": {"1": 1, "2": 2, "3": 1, "4": 1}}
    assert payload["order_count"] == 1 and payload["open_order_count"] == 1
    assert payload["closed_loop"] is False
    assert payload["images"][0]["id"] == 30
    assert payload["video_jobs"][0]["id"] == 20
    assert payload["video_jobs"][0]["route_name"] == "K12 上行巡检"


def test_task_list_filters_and_detections():
    client, _db = build_client()

    by_route = client.get("/api/tasks", params={"route_id": 2}).json()
    by_device = client.get("/api/tasks", params={"device_id": 3}).json()
    by_road = client.get("/api/tasks", params={"road_id": 4}).json()

    assert [row["code"] for row in by_route] == ["T20260101001"]
    assert [row["code"] for row in by_device] == ["T20260101001"]
    assert [row["code"] for row in by_road] == ["T20260101002"]
    assert by_route[0]["detection_count"] == 5
    assert by_route[0]["route_waypoint_count"] == 3
    assert by_route[0]["order_count"] == 1 and by_route[0]["open_order_count"] == 1
    assert by_route[0]["closed_loop"] is False
    assert by_road[0]["detection_count"] == 1
    assert by_road[0]["order_count"] == 0 and by_road[0]["closed_loop"] is False


def test_task_creation_inherits_road_and_waypoints_from_route():
    client, _db = build_client()

    payload = client.post("/api/tasks", json={
        "name": "K12 复查", "route_id": 2, "planned_date": "2026-02-09"}).json()

    assert payload["road_id"] == 1 and payload["total_waypoints"] == 3
    assert payload["route_waypoint_count"] == 3
    assert payload["planned_date"] == "2026-02-09"
    assert client.post("/api/tasks", json={"name": "x", "route_id": 999}).status_code == 400
    assert client.post("/api/tasks", json={"name": "x", "planned_date": "2026-13-01"}).status_code == 400


def test_route_detail_lists_linked_tasks_and_videos():
    client, db = build_client()
    db.add(VideoInspectionJob(id=22, task_id=10, filename="second.mp4",
                              storage_path="T10/second.mp4", video_format="MP4", size_bytes=10,
                              checksum="sha-second", status="queued", sample_interval_seconds=2.0))
    db.commit()

    detail = client.get("/api/routes/2").json()
    roads = client.get("/api/roads/1").json()

    assert [row["code"] for row in detail["tasks"]] == ["T20260101001"]
    assert detail["task_count"] == 1 and detail["road_code"] == "G85"
    assert roads["route_count"] == 1 and roads["task_count"] == 1
    assert client.get("/api/routes/999").status_code == 404
    assert client.get("/api/roads/999").status_code == 404


def test_task_invalid_transition_reports_allowed_actions_and_completion_wins_progress():
    client, _db = build_client(role="operator")
    invalid = client.post("/api/tasks/10/transition", json={"action": "start"})
    assert invalid.status_code == 409
    assert invalid.json()["detail"] == {
        "message": "任务当前状态 completed 不允许执行 start",
        "current_status": "completed", "allowed_actions": [],
    }

    created = client.post("/api/tasks", json={"name": "状态机验收"})
    task_id = created.json()["id"]
    assert client.post(f"/api/tasks/{task_id}/transition", json={"action": "start"}).status_code == 200
    path = f"/api/tasks/{task_id}/transition"
    assert client.post(path, json={"action": "pause"}).status_code == 400
    assert client.post(path, json={"action": "pause", "checkpoint_waypoint": 0}).status_code == 200
    assert client.post(path, json={"action": "resume"}).status_code == 200
    completed = client.post(f"/api/tasks/{task_id}/transition", json={
        "action": "complete", "progress_percent": 15,
    })
    assert completed.status_code == 200
    assert completed.json()["progress_percent"] == 100


def test_order_requires_detection_and_duplicate_approval_has_one_event():
    client, db = build_client(role="decision")
    missing = client.post("/api/orders", json={"title": "无来源工单"})
    assert missing.status_code == 400
    assert db.query(WorkOrder).count() == 1

    first = client.post("/api/orders/300/action", json={"action": "approved"})
    repeated = client.post("/api/orders/300/action", json={"action": "approved"})
    assert first.status_code == 200
    assert repeated.status_code == 409
    assert repeated.json()["detail"]["allowed_actions"] == ["dispatched", "rejected"]
    assert db.query(OrderEvent).filter(OrderEvent.order_id == 300,
                                       OrderEvent.event == "approved").count() == 1


def test_non_decision_role_cannot_approve_order():
    client, db = build_client(role="operator")
    response = client.post("/api/orders/300/action", json={"action": "approved"})
    assert response.status_code == 403
    assert db.get(WorkOrder, 300).status == "pending"


def test_three_role_handoff():
    client, db = build_client("reviewer")
    user = client.app.dependency_overrides[get_current_user]()

    def todos():
        return {item["type"]: item["count"] for item in client.get("/api/dashboard/todos").json()["items"]}

    queue = client.get("/api/reviews/queue", params={"task_id": 10}).json()
    assert queue and all(row["task_id"] == 10 for row in queue)
    assert client.get("/api/reviews/queue", params={"task_id": 999}).json() == []
    user.role = "operator"
    provisional = client.post("/api/assessments/generate/100")
    assert provisional.status_code == 200
    assessment_id = provisional.json()["id"]
    user.role = "reviewer"
    review = {"detection_id": 100, "action": "modify", "cls": "rock", "level": 4,
              "bbox": [0.1, 0.2, 0.2, 0.25], "comment": " 核查确认路面异物为落石 "}
    corrected = client.post("/api/reviews", json=review)
    assert corrected.status_code == 200
    assert corrected.json()["comment"] == "核查确认路面异物为落石"
    assert corrected.json()["after_value"]["category"] == "A"
    assert corrected.json()["after_value"]["area_ratio"] == pytest.approx(0.05)
    assert client.post("/api/reviews", json=review).status_code == 409
    user.role = "decision"
    assessment = client.get(f"/api/assessments/{assessment_id}").json()
    assert assessment["level"] == 4
    assert assessment["risk_index"] > provisional.json()["risk_index"]
    assert assessment["suggestion"] != provisional.json()["suggestion"]
    assert client.post("/api/orders", json={"title": "误报", "detection_id": 102}).status_code == 409
    order = client.post("/api/orders", json={"title": "巡检处置", "detection_id": 100}).json()
    assert order["assessment_id"] == assessment_id
    path = f"/api/orders/{order['id']}/action"

    def act(action):
        return client.post(path, json={"action": action, "note": "现场核实"}).status_code

    assert act("approved") == 200
    assert "order_approved" not in todos()  # 历史无清单工单不进入决策交接队列
    assert act("dispatched") == 200
    assert "order_dispatched" not in todos()
    assert "task_open_loop" not in todos()
    assert client.get("/api/tasks/10").json()["stats"]["closed_loop"] is False
    user.role, user.id = "operator", 11
    assert "order_dispatched" not in todos()
    assert act("processing") == 403
    user.role, user.id = "decision", 9
    assert act("processing") == 200
    assert "order_processing" not in todos()
    assert act("done") == 200
    assert "order_done" not in todos()
    assert client.get("/api/tasks/10").json()["stats"]["closed_loop"] is False
    assert act("closed") == 200
    assert "order_done" not in todos()
    task_detail = client.get("/api/tasks/10").json()
    assert task_detail["stats"]["closed_loop"] is False   # 夹具里的 300 号工单仍未闭环
    assert task_detail["stats"]["open_order_count"] == 1
    for action in ("approved", "dispatched", "processing", "done", "closed"):
        response = client.post("/api/orders/300/action",
                               json={"action": action, "note": "现场核实"})
        assert response.status_code == 200
    assert "task_open_loop" not in todos()
    task_detail = client.get("/api/tasks/10").json()
    assert task_detail["stats"]["closed_loop"] is False  # 其他有效病害仍待养护清单
    assert task_detail["stats"]["open_order_count"] == 0
    assert task_detail["cycle_status"] == "review"
    assert task_detail["closed_loop"] is False and task_detail["open_order_count"] == 0


def test_inspection_cycle_waits_for_review_manual_and_every_repair():
    from app.models import MaintenanceManual

    client, db = build_client("decision")
    detection = db.get(Detection, 105)
    assert orders.cycle_statuses(db, {11})[11] == "review"
    detection.review_status = "modified"
    detection.submission_status = "submitted"
    db.commit()
    assert orders.cycle_statuses(db, {11})[11] == "handoff"

    order = WorkOrder(id=999, code="WO-CYCLE-999", title="坑槽修复", detection_id=105, status="pending")
    db.add(order)
    db.commit()
    assert orders.cycle_statuses(db, {11})[11] == "handoff"
    db.add(MaintenanceManual(id=999, detection_id=105, order_id=999,
                             snapshot="{}", content="{}", model="reviewed"))
    db.commit()
    assert orders.cycle_statuses(db, {11})[11] == "repair"
    order.status = "closed"
    db.commit()
    assert orders.cycle_statuses(db, {11})[11] == "closed"
    assert client.get("/api/tasks/11").json()["stats"]["closed_loop"] is True

    db.add(Detection(id=999, image_id=34, task_id=11, cls="surface_damage",
                     review_status="confirmed", submission_status="submitted"))
    db.commit()
    assert orders.cycle_statuses(db, {11})[11] == "handoff"
    assert client.get("/api/tasks/11").json()["stats"]["closed_loop"] is False


def test_report_includes_unscheduled_tasks_and_respects_planned_day():
    client, db = build_client("decision")
    task = db.get(Task, 10)
    task.created_at = datetime(2026, 1, 1, 18)
    task.started_at = datetime(2026, 1, 2, 23, 59)
    task.planned_date = None
    db.commit()

    def included(day):
        params = dict(task_id=10, start=day, end=day)
        return bool(client.get("/api/report/summary", params=params).json()["rows"])

    assert included("2026-01-02") and not included("2026-01-01")
    task.started_at = None
    db.commit()
    assert included("2026-01-01")
    task.planned_date = datetime(2026, 1, 3).date()
    db.commit()
    assert included("2026-01-03") and not included("2026-01-01")


def test_explicit_handoff_return_resubmit_and_decision_gate():
    client, db = build_client("operator")
    user = client.app.dependency_overrides[get_current_user]()
    d = db.get(Detection, 100)
    d.submission_status = "draft"
    db.commit()
    user.role = "reviewer"
    assert 100 not in [r["id"] for r in client.get("/api/reviews/queue").json()]
    assert client.get("/api/detections/100").status_code == 404
    assert client.post("/api/reviews", json={"detection_id":100, "action":"confirm"}).status_code == 409
    assert client.post("/api/reviews/submissions", json={"scope":"video", "scope_id":20}).status_code == 403
    user.role = "decision"
    assert client.post("/api/assessments/generate/100").status_code == 409
    assert client.post("/api/orders", json={"title":"test","detection_id":100}).status_code == 409
    user.role = "operator"
    result = client.post("/api/reviews/submissions", json={"scope":"video","scope_id":20})
    assert result.status_code == 200, result.text
    assert result.json()["submitted_count"] == 1
    assert client.post("/api/reviews/submissions", json={"scope":"video","scope_id":20}).json()["already_submitted"]
    user.role = "reviewer"
    assert 100 in [r["id"] for r in client.get("/api/reviews/queue").json()]
    response = client.post("/api/reviews", json={"detection_id":100,"action":"return","comment":"need clearer evidence"})
    assert response.status_code == 200, response.text
    assert 100 not in [r["id"] for r in client.get("/api/reviews/queue").json()]
    user.role = "operator"
    assert client.post("/api/reviews/submissions", json={"scope":"selected","detection_ids":[100]}).status_code == 400
    assert client.post("/api/reviews/submissions", json={"scope":"selected","detection_ids":[100],"note":"added evidence"}).status_code == 200
    user.role = "reviewer"
    assert client.post("/api/reviews", json={"detection_id":100,"action":"confirm"}).status_code == 200
    user.role = "decision"
    assert client.post("/api/assessments/generate/100").status_code == 200
    assert client.post("/api/orders", json={"title":"test","detection_id":100}).status_code == 200


def test_clean_result_is_audited_and_failed_video_cannot_submit():
    client, db = build_client("operator")
    user = client.app.dependency_overrides[get_current_user]()
    job = db.get(VideoInspectionJob, 20)
    job.status = "failed"
    db.add(Image(id=80, task_id=11, filename="clean.jpg", storage_path="clean.jpg",
                 format="JPEG", size_bytes=12, detect_status="detected"))
    db.commit()
    assert client.post("/api/reviews/submissions", json={"scope":"video","scope_id":20}).status_code == 409
    result = client.post("/api/reviews/submissions", json={"scope":"image","scope_id":80})
    assert result.status_code == 200, result.text
    batch = result.json()["batch"]
    assert batch["detection_ids"] == []
    assert client.post("/api/reviews/submissions", json={"scope":"image","scope_id":80}).json()["already_submitted"]
    assert client.post(f"/api/reviews/submissions/{batch['id']}/confirm-empty").status_code == 403
    user.role = "reviewer"
    assert client.post(f"/api/reviews/submissions/{batch['id']}/confirm-empty").json()["empty_reviewed_at"]
    records = client.get("/api/reviews/submissions").json()
    assert records[0]["images"][0]["id"] == 80



def test_review_manual_ai_handoff_and_assigned_repair_closure(monkeypatch):
    client, db = build_client("reviewer")
    user = client.app.dependency_overrides[get_current_user]()
    calls = []
    sections = {key: f"test section {key}" for key in maintenance.ManualContent.model_fields}
    monkeypatch.setattr(maintenance, "get_settings", lambda: SimpleNamespace(llm_configured=True, llm_model="test-model"))
    monkeypatch.setattr(maintenance, "_limit", lambda *_args: None)
    def fake_call(messages, **kwargs):
        calls.append(messages)
        return json.dumps(sections)
    monkeypatch.setattr(maintenance, "_call", fake_call)
    # Pending results cannot trigger model usage at all.
    assert client.post("/api/maintenance-manuals/generate", json={"detection_id":100}).status_code == 409
    assert not calls
    # Confirm an actual detection before building the draft.
    assert client.post("/api/reviews", json={"detection_id":100,"action":"confirm"}).status_code == 200
    response = client.post("/api/maintenance-manuals/generate", json={"detection_id":100})
    assert response.status_code == 200, response.text
    manual = response.json()
    mid = manual["id"]
    assert manual["status"] == "draft" and manual["review_id"]
    assert manual["location"]["road_name"] == "渝昆高速 K12+300-K18+000"
    assert manual["location"]["task_code"] == "T20260101001"
    assert manual["location"]["gps_lat"] is None
    assert manual["location"]["verification_required"] is True
    candidates = client.get("/api/maintenance-manuals/candidates", params={"detection_id":100})
    assert candidates.status_code == 200 and candidates.json()[0]["manual_id"] == mid
    assert manual["content"] == sections and len(calls) == 1
    assert "gps" not in calls[0][1]["content"].lower() and "frame30.jpg" not in calls[0][1]["content"]
    assert client.post("/api/maintenance-manuals/generate", json={"detection_id":100}).json()["id"] == mid
    assert len(calls) == 1
    user.role = "decision"
    assert client.get(f"/api/maintenance-manuals/{mid}").status_code == 404
    user.role = "reviewer"
    sections["repair_plan"] = "reviewer edited plan"
    updated = client.put(f"/api/maintenance-manuals/{mid}", json={"revision":1,"content":sections}).json()
    assert updated["revision"] == 2
    assert client.put(f"/api/maintenance-manuals/{mid}", json={"revision":1,"content":sections}).status_code == 409
    assert client.post(f"/api/maintenance-manuals/{mid}/submit", json={"revision":2,"confirmed":False}).status_code == 400
    response = client.post(f"/api/maintenance-manuals/{mid}/submit", json={"revision":2,"confirmed":True})
    assert response.status_code == 200, response.text
    order_id = response.json()["order_id"]
    assert response.json()["status"] == "pending"
    assert "渝昆高速" in db.get(WorkOrder, order_id).title
    assert client.post(f"/api/maintenance-manuals/{mid}/submit",json={"revision":2,"confirmed":True}).json()["order_id"] == order_id
    assert client.put(f"/api/maintenance-manuals/{mid}",json={"revision":2,"content":sections}).status_code == 409
    db.add(User(id=12, username="repair12", password_hash="x", role="decision", status="active"))
    db.commit()
    user.role = "decision"
    order = client.get(f"/api/orders/{order_id}").json()
    assert order["manual_id"] == mid
    assert order_id in {item["id"] for item in client.get("/api/orders", params={"manual_only": True}).json()}
    assert any(item["type"] == "order_pending" for item in client.get("/api/dashboard/todos").json()["items"])
    assert order["maintenance_manual"]["content"]["repair_plan"] == sections["repair_plan"]
    assert client.delete(f"/api/orders/{order_id}").status_code == 409
    def act(action, **extra):
        return client.post(f"/api/orders/{order_id}/action",json={"action":action,**extra})
    assert act("approved").status_code == 400
    assert act("approved", note="site reviewed; maintenance engineer approved").status_code == 400
    assert act("approved", manual_revision=2, note="site reviewed; maintenance engineer approved").status_code == 200
    assert act("dispatched").status_code == 400
    assert act("dispatched", assignee_id=12, assignee_unit="road maintenance", deadline="2099-01-01").status_code == 200
    assert act("processing").status_code == 403
    user.id=12
    assert act("processing").status_code == 200
    assert act("done").status_code == 400
    assert act("done", note="repair completed, field record A").status_code == 200
    assert act("closed").status_code == 400
    assert act("rework").status_code == 400
    assert act("rework", note="acceptance requires additional field check").json()["status"] == "processing"
    assert act("done", note="repair completed, field record A").status_code == 200
    assert act("closed", note="authorized inspection accepted").status_code == 200
    user.role="reviewer"
    final = client.get(f"/api/maintenance-manuals/{mid}").json()
    assert final["status"] == "closed"
    assert final["order"]["finish_note"] == "repair completed, field record A"
    assert [e["event"] for e in final["events"]] == ["created","manual_submitted","approved","dispatched","processing","done","rework","done","closed"]


def test_manual_provider_failure_does_not_create_a_fake_plan(monkeypatch):
    client, db = build_client("reviewer")
    from app.models import MaintenanceManual
    monkeypatch.setattr(maintenance, "get_settings", lambda: SimpleNamespace(llm_configured=True, llm_model="test-model"))
    monkeypatch.setattr(maintenance, "_limit", lambda *_args: None)
    monkeypatch.setattr(maintenance, "_call", lambda *args, **kw: "not structured")
    response = client.post("/api/maintenance-manuals/generate", json={"detection_id":101})
    assert response.status_code == 502, response.text
    assert db.query(MaintenanceManual).count() == 0
