from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import base
from app.core.deps import get_current_user
from app.db import Base, get_db
from app.models import Device, FlightRoute, Road, Task

WAYPOINTS = [
    {"lat": 25.04, "lng": 102.71, "action": "transit"},
    {"lat": 25.04, "lng": 102.75, "action": "photo", "dwell_s": 6},
    {"lat": 25.08, "lng": 102.75, "action": "home"},
]


def build_client(role="operator"):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    sequence = {"value": 200}

    @event.listens_for(Session, "before_flush")
    def assign_ids(session, _ctx, _instances):
        for obj in session.new:
            if hasattr(obj, "id") and getattr(obj, "id", None) is None:
                sequence["value"] += 1
                obj.id = sequence["value"]

    db = Session()
    db.add(Road(id=1, code="G85", name="渝昆高速 K12+300-K18+000", region="云南", length_km=5.7))
    db.add(Device(id=2, code="DJI-01", name="M30T 一号机"))
    db.commit()
    user = SimpleNamespace(id=8, username=f"{role}01", role=role, status="active",
                           must_change_password=False)
    app = FastAPI()
    app.include_router(base.router, prefix="/api")
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app), db


def test_create_route_derives_metrics_from_real_waypoints():
    client, db = build_client()

    response = client.post("/api/routes", json={
        "code": "R-001", "name": "K12 上行巡检", "road_id": 1,
        "altitude_m": 80, "speed_ms": 8, "waypoints": WAYPOINTS,
    })

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["waypoint_count"] == 3
    assert payload["distance_km"] == pytest.approx(8.48, abs=0.01)
    assert payload["est_duration_min"] == 18                        # 8.48 km / 8 m/s + 6 s 悬停
    assert [point["index"] for point in payload["waypoints"]] == [0, 1, 2]
    assert [point["alt_m"] for point in payload["waypoints"]] == [80.0, 80.0, 80.0]
    assert payload["waypoints"][0]["cumulative_km"] == 0.0
    assert payload["waypoints"][1]["cumulative_km"] == pytest.approx(4.03, abs=0.01)
    assert payload["geometry"]["type"] == "LineString"
    assert payload["geometry"]["coordinates"][0] == [102.71, 25.04]
    assert payload["road_name"] == "渝昆高速 K12+300-K18+000"
    assert payload["task_count"] == 0
    stored = db.get(FlightRoute, payload["id"])
    assert stored.waypoints.count('"lat"') == 3


def test_changing_route_speed_recalculates_duration_without_replacing_waypoints():
    client, db = build_client()
    created = client.post("/api/routes", json={
        "code": "R-SPEED", "name": "调速验收", "altitude_m": 80,
        "speed_ms": 8, "waypoints": WAYPOINTS,
    }).json()

    changed = client.put(f"/api/routes/{created['id']}", json={
        "code": "R-SPEED", "name": "调速验收", "altitude_m": 80,
        "speed_ms": 16,
    })
    assert changed.status_code == 200
    assert changed.json()["waypoint_count"] == 3
    assert changed.json()["est_duration_min"] == 9
    assert db.get(FlightRoute, created["id"]).est_duration_min == 9


@pytest.mark.parametrize("waypoints,detail", [
    ([WAYPOINTS[0]], "2 到 500"),
    ([{"lat": 95.0, "lng": 102.0}, {"lat": 25.0, "lng": 102.0}], "纬度"),
    ([{"lat": 25.0, "lng": 102.0}, {"lat": 25.0, "lng": 102.0}], "重复"),
    ([{"lat": 25.0, "lng": 102.0}, {"lat": 25.1, "lng": 102.0, "action": "teleport"}], "动作"),
    ([{"lat": 25.0, "lng": 102.0}, {"lat": 25.1, "lng": 102.0, "alt_m": 900}], "高度"),
])
def test_route_planning_rejects_invalid_waypoints(waypoints, detail):
    client, db = build_client()

    response = client.post("/api/routes", json={
        "code": "R-BAD", "name": "非法航线", "altitude_m": 80, "speed_ms": 8, "waypoints": waypoints,
    })

    assert response.status_code == 400
    assert detail in response.json()["detail"]
    assert db.query(FlightRoute).count() == 0


def test_route_write_validates_references_and_limits():
    client, _db = build_client()
    body = {"code": "R-002", "name": "参考路段缺失", "waypoints": WAYPOINTS}

    missing_road = client.post("/api/routes", json={**body, "road_id": 999})
    high = client.post("/api/routes", json={**body, "altitude_m": 1200})
    fast = client.post("/api/routes", json={**body, "speed_ms": 90})
    duplicate_code = client.post("/api/routes", json=body)
    again = client.post("/api/routes", json=body)

    assert missing_road.status_code == 400 and "路段" in missing_road.json()["detail"]
    assert high.status_code == 400 and "高度" in high.json()["detail"]
    assert fast.status_code == 400 and "速度" in fast.json()["detail"]
    assert duplicate_code.status_code == 200
    assert again.status_code == 409


def test_put_route_without_waypoint_field_keeps_planned_path():
    client, db = build_client()
    created = client.post("/api/routes", json={
        "code": "R-003", "name": "台账改名", "altitude_m": 80, "speed_ms": 8,
        "waypoints": WAYPOINTS,
    }).json()

    renamed = client.put(f"/api/routes/{created['id']}", json={
        "code": "R-003", "name": "台账改名（修正）", "altitude_m": 90, "speed_ms": 10,
    })

    assert renamed.status_code == 200
    payload = renamed.json()
    assert payload["name"] == "台账改名（修正）"
    assert payload["waypoint_count"] == 3                       # 未被表格编辑清空
    assert payload["distance_km"] == created["distance_km"]
    assert payload["est_duration_min"] == 15                     # 同一航点几何按 10 m/s 重算
    assert [p["index"] for p in payload["waypoints"]] == [0, 1, 2]

    cleared = client.put(f"/api/routes/{created['id']}", json={
        "code": "R-003", "name": "清空规划", "waypoints": [],
    }).json()
    assert cleared["waypoints"] is None and cleared["geometry"] is None
    assert cleared["waypoint_count"] is None and cleared["distance_km"] is None


def test_put_route_replaces_waypoints_and_recomputes_geometry():
    client, _db = build_client()
    created = client.post("/api/routes", json={
        "code": "R-004", "name": "改线", "altitude_m": 80, "speed_ms": 8, "waypoints": WAYPOINTS,
    }).json()

    moved = client.put(f"/api/routes/{created['id']}", json={
        "code": "R-004", "name": "改线", "altitude_m": 80, "speed_ms": 8,
        "waypoints": [WAYPOINTS[0], {"lat": 25.06, "lng": 102.71, "action": "photo"}],
    }).json()

    assert moved["waypoint_count"] == 2
    assert moved["distance_km"] == pytest.approx(2.22, abs=0.05)
    assert moved["geometry"]["coordinates"] == [[102.71, 25.04], [102.71, 25.06]]


def test_route_detail_lists_linked_tasks_and_filters():
    client, db = build_client()
    route = client.post("/api/routes", json={
        "code": "R-005", "name": "联动航线", "road_id": 1, "altitude_m": 80, "speed_ms": 8,
        "waypoints": WAYPOINTS,
    }).json()
    db.add_all([
        Task(id=10, code="T-1", name="执行中任务", status="running", route_id=route["id"],
             road_id=1, device_id=2, progress_percent=40, image_count=3),
        Task(id=11, code="T-2", name="待执行任务", status="pending", route_id=route["id"],
             road_id=1, progress_percent=0, image_count=0),
    ])
    db.commit()

    detail = client.get(f"/api/routes/{route['id']}").json()
    filtered = client.get("/api/routes", params={"road_id": 1}).json()
    other = client.get("/api/routes", params={"road_id": 999}).json()

    assert [task["code"] for task in detail["tasks"]] == ["T-2", "T-1"]
    assert detail["task_count"] == 2 and detail["road_name"] == "渝昆高速 K12+300-K18+000"
    assert [item["code"] for item in filtered] == ["R-005"]
    assert other == []


def test_route_kml_export_uses_stored_waypoints():
    client, _db = build_client()
    empty = client.post("/api/routes", json={"code": "R-006", "name": "仅台账"}).json()
    planned = client.post("/api/routes", json={
        "code": "R-007", "name": "可导出航线", "altitude_m": 60, "speed_ms": 6,
        "waypoints": WAYPOINTS,
    }).json()

    missing = client.get("/api/routes/9999/kml")
    not_planned = client.get(f"/api/routes/{empty['id']}/kml")
    kml = client.get(f"/api/routes/{planned['id']}/kml")

    assert missing.status_code == 404
    assert not_planned.status_code == 409
    assert kml.status_code == 200
    assert kml.headers["content-type"].startswith("application/vnd.google-earth.kml+xml")
    assert "attachment" in kml.headers["content-disposition"]
    body = kml.text
    assert "<name>R-007 可导出航线</name>" in body
    assert "102.71,25.04,60" in body
    assert body.count("<Placemark>") == 4


def test_route_linked_to_task_cannot_be_deleted():
    client, db = build_client()
    route = client.post("/api/routes", json={"code": "R-008", "name": "被引用"}).json()
    db.add(Task(id=12, code="T-3", name="引用该航线的任务", status="pending",
                route_id=route["id"])); db.commit()

    blocked = client.delete(f"/api/routes/{route['id']}")

    assert blocked.status_code == 409
    assert db.get(FlightRoute, route["id"]) is not None


def test_viewer_role_cannot_write_routes():
    client, db = build_client(role="viewer")

    response = client.post("/api/routes", json={"code": "R-009", "name": "只读角色"})

    assert response.status_code == 403
    assert db.query(FlightRoute).count() == 0


def test_road_geometry_persists_and_derives_length():
    client, db = build_client()

    created = client.post("/api/roads", json={
        "code": "S320", "name": "省道 K0-K5", "road_class": "省道", "region": "云南",
        "geometry": {"type": "LineString",
                     "coordinates": [[102.60, 25.00], [102.60, 25.04], [102.65, 25.04]]},
    })

    assert created.status_code == 200, created.text
    payload = created.json()
    assert payload["length_km"] == pytest.approx(9.49, abs=0.02)   # 4.45 km 南北 + 5.04 km 东西
    assert payload["geometry_points"] == 3
    assert payload["route_count"] == 0 and payload["task_count"] == 0
    assert db.get(Road, payload["id"]).geometry.startswith('{"type"')

    listed = client.get("/api/roads").json()
    assert [road["code"] for road in listed] == ["G85", "S320"]
    assert listed[0]["geometry"] is None                            # 老数据无几何也不报错


def test_road_geometry_validation_and_reference_guard():
    client, db = build_client()
    road = client.post("/api/roads", json={
        "code": "S321", "name": "参考几何",
        "geometry": {"type": "LineString", "coordinates": [[102.6, 25.0], [102.7, 25.1]]},
    }).json()

    bad_type = client.post("/api/roads", json={
        "code": "S322", "name": "非法几何", "geometry": {"type": "Point", "coordinates": [1, 2]},
    })
    bad_pair = client.put(f"/api/roads/{road['id']}", json={
        "code": "S321", "name": "非法坐标",
        "geometry": {"type": "LineString", "coordinates": [[102.6, 25.0], [190.0, 25.1]]},
    })
    linked = client.post("/api/routes", json={"code": "R-010", "name": "挂在路段上",
                                              "road_id": road["id"]}).json()
    blocked = client.delete(f"/api/roads/{road['id']}")

    assert bad_type.status_code == 400 and "LineString" in bad_type.json()["detail"]
    assert bad_pair.status_code == 400 and "经度" in bad_pair.json()["detail"]
    assert linked["road_name"] == "参考几何"
    assert blocked.status_code == 409
    assert db.get(Road, road["id"]) is not None
    assert client.get(f"/api/roads/{road['id']}").json()["route_count"] == 1


def test_legacy_dirty_waypoint_row_degrades_to_unplanned():
    client, db = build_client()
    db.add(FlightRoute(id=30, code="R-LEGACY", name="历史脏数据", waypoints="{not-json"))
    db.commit()

    payload = client.get("/api/routes/30").json()

    assert payload["waypoints"] is None and payload["geometry"] is None
    assert payload["waypoint_count"] is None and payload["task_count"] == 0


def test_device_delete_guard_and_task_reference_count():
    client, db = build_client()
    db.add(Task(id=13, code="T-4", name="占用设备", status="pending", device_id=2)); db.commit()

    listed = client.get("/api/devices").json()
    blocked = client.delete("/api/devices/2")

    assert listed[0]["task_count"] == 1
    assert blocked.status_code == 409


def test_device_fleet_details_round_trip():
    client, _db = build_client()
    payload = {
        "code": "UAV-NEW", "name": "巡检机", "manufacturer": "测试厂家", "model": "X1",
        "sn": "SN-001", "payload": "可见光/热成像", "firmware_version": "1.2.3",
        "keeper": "张巡检", "status": "idle", "max_endurance_min": 42,
        "last_maintain_at": "2026-12-01", "maintenance_cycle_days": 60,
    }
    created = client.post("/api/devices", json=payload)
    assert created.status_code == 200
    device_id = created.json()["id"]
    listed = next(item for item in client.get("/api/devices").json() if item["id"] == device_id)
    assert all(listed[key] == value for key, value in payload.items())

    payload["last_maintain_at"] = "2026-12-20"
    updated = client.put(f"/api/devices/{device_id}", json=payload)
    assert updated.status_code == 200
    assert updated.json()["last_maintain_at"] == "2026-12-20"
    payload["maintenance_cycle_days"] = 0
    assert client.put(f"/api/devices/{device_id}", json=payload).status_code == 422
