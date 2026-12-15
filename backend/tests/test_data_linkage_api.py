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

from app.api import base, detections, orders, report, reviews, tasks, video_inspections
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
    for module in (base, tasks, detections, orders, report, reviews, video_inspections):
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
        "total": 5, "pending": 2, "confirmed": 2, "modified": 0, "rejected": 1,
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
        "level_counts": {"1": 1, "2": 2, "3": 1, "4": 1}}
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
    assert by_road[0]["detection_count"] == 1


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
