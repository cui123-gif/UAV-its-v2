import math

import pytest

from app.services import geo


def test_haversine_matches_known_earthArc():
    one_degree_lat = geo.haversine_km({"lat": 25.0, "lng": 102.0}, {"lat": 26.0, "lng": 102.0})
    assert one_degree_lat == pytest.approx(111.195, abs=0.5)
    same_point = geo.haversine_km({"lat": 25.0, "lng": 102.0}, {"lat": 25.0, "lng": 102.0})
    assert same_point == 0.0


def test_route_length_sums_segments():
    points = [{"lat": 25.0, "lng": 102.0}, {"lat": 26.0, "lng": 102.0}, {"lat": 26.0, "lng": 103.0}]
    assert geo.route_length_km(points) == pytest.approx(
        geo.haversine_km(points[0], points[1]) + geo.haversine_km(points[1], points[2]))
    assert geo.route_length_km([points[0]]) == 0.0


def test_estimate_duration_adds_hover_time_and_uses_ceiling():
    assert geo.estimate_duration_min(4.32, 8.0) == 9           # 4320 m / 8 m/s = 540 s
    assert geo.estimate_duration_min(4.32, 8.0, dwell_s_total=90) == 11
    assert geo.estimate_duration_min(0.04, 8.0) == 1
    assert geo.estimate_duration_min(0.0, None, dwell_s_total=150) == 3
    assert geo.estimate_duration_min(1.0, None) is None


def test_clean_waypoints_normalises_every_field():
    cleaned = geo.clean_waypoints([
        {"lat": "25.04", "lng": "102.71", "action": "PHOTO", "dwell_s": "5", "note": "  桥面  "},
        {"lat": 25.05, "lng": 102.72, "alt_m": 60, "note": ""},
    ], default_altitude_m=80)
    assert cleaned[0]["index"] == 0 and cleaned[1]["index"] == 1
    assert cleaned[0]["alt_m"] == 80.0 and cleaned[1]["alt_m"] == 60.0
    assert cleaned[0]["action"] == "photo" and cleaned[1]["action"] == "transit"
    assert cleaned[0]["dwell_s"] == 5 and cleaned[1]["dwell_s"] == 0
    assert cleaned[0]["note"] == "桥面" and cleaned[1]["note"] is None
    assert cleaned[0]["lat"] == pytest.approx(25.04)


@pytest.mark.parametrize("payload,message", [
    ([{"lat": 25.0, "lng": 102.0}], "2 到 500"),
    ([{"lat": 91.0, "lng": 102.0}, {"lat": 25.0, "lng": 102.0}], "纬度"),
    ([{"lat": 25.0, "lng": 181.0}, {"lat": 25.0, "lng": 102.0}], "经度"),
    ([{"lat": 25.0, "lng": 102.0}, {"lat": 25.0, "lng": 102.0}], "重复"),
    ([{"lat": 25.0, "lng": 102.0}, {"lat": 25.1, "lng": 102.0, "alt_m": 900}], "高度"),
    ([{"lat": 25.0, "lng": 102.0}, {"lat": 25.1, "lng": 102.0, "dwell_s": 601}], "悬停"),
    ([{"lat": 25.0, "lng": 102.0}, {"lat": 25.1, "lng": 102.0, "action": "fly"}], "动作"),
    ([{"lat": float("nan"), "lng": 102.0}, {"lat": 25.0, "lng": 102.0}], "有限"),
    ("not-a-list", "数组"),
])
def test_clean_waypoints_rejects_bad_data(payload, message):
    with pytest.raises(geo.GeoError) as error:
        geo.clean_waypoints(payload)
    assert message in str(error.value)


def test_clean_waypoints_rejects_infinite_coordinates():
    with pytest.raises(geo.GeoError):
        geo.clean_waypoints([{"lat": float("inf"), "lng": 102.0}, {"lat": 25.0, "lng": 102.0}])


def test_annotate_waypoints_carries_cumulative_distance_and_bearing():
    points = geo.clean_waypoints([
        {"lat": 25.0, "lng": 102.0}, {"lat": 26.0, "lng": 102.0}, {"lat": 26.0, "lng": 102.0 + 0.001},
    ])
    marked = geo.annotate_waypoints(points)
    assert marked[0]["cumulative_km"] == 0.0
    assert marked[1]["cumulative_km"] == pytest.approx(111.195, abs=0.5)
    assert marked[1]["bearing_deg"] == pytest.approx(90.0, abs=0.1)
    assert marked[-1]["bearing_deg"] is None


def test_geojson_line_and_geometry_validation_roundtrip():
    points = geo.clean_waypoints([{"lat": 25.0, "lng": 102.0}, {"lat": 25.1, "lng": 102.2}])
    line = geo.to_geojson_line(points)
    assert line["type"] == "LineString"
    assert line["coordinates"] == [[102.0, 25.0], [102.2, 25.1]]
    assert geo.clean_geometry(line) == line
    assert geo.clean_geometry(None) is None
    assert geo.geometry_to_waypoints(line)[1] == {
        "lat": 25.1, "lng": 102.2, "alt_m": None, "action": "transit", "dwell_s": 0, "note": None}
    for broken, message in [
        ({"type": "Polygon", "coordinates": []}, "LineString"),
        ({"type": "LineString", "coordinates": [[102.0, 25.0]]}, "2 到 2000"),
        ({"type": "LineString", "coordinates": [[102.0, 25.0], [200.0, 25.0]]}, "经度"),
        ({"type": "LineString", "coordinates": [[102.0, 25.0], "bad"]}, "[经度, 纬度]"),
        ("string", "GeoJSON"),
    ]:
        with pytest.raises(geo.GeoError) as error:
            geo.clean_geometry(broken)
        assert message in str(error.value)


def test_load_waypoints_tolerates_legacy_and_dirty_rows():
    assert geo.load_waypoints(None) is None
    assert geo.load_waypoints("") is None
    assert geo.load_waypoints("not json") is None
    assert geo.load_waypoints("{}") is None
    assert geo.load_waypoints('[{"lat": 999, "lng": 0}]') is None
    stored = '[{"lat": 25.0, "lng": 102.0, "action": "photo"}, {"lat": 25.01, "lng": 102.0, "action": "transit"}]'
    loaded = geo.load_waypoints(stored)
    assert [point["cumulative_km"] for point in loaded] == [0.0, pytest.approx(1.1135, abs=0.01)]
    assert math.isclose(loaded[0]["lat"], 25.0)


def test_build_kml_exports_track_and_numbered_waypoints():
    points = geo.annotate_waypoints(geo.clean_waypoints([
        {"lat": 25.0, "lng": 102.0, "action": "photo", "dwell_s": 10, "note": "A&B<桥>"},
        {"lat": 25.01, "lng": 102.02, "action": "home"},
    ]))
    kml = geo.build_kml("渝昆高速 K12", "R-001", points, default_altitude_m=80)
    assert kml.startswith('<?xml version="1.0" encoding="UTF-8"?>')
    assert "<name>R-001 渝昆高速 K12</name>" in kml
    assert "25.0,102.0" not in kml          # KML 使用 经度,纬度,高程
    assert "102.0,25.0,80" in kml
    assert "102.02,25.01,80" in kml
    assert "1 拍照" in kml and "2 返航" in kml
    assert "悬停 10 s" in kml
    assert "A&amp;B&lt;桥&gt;" in kml
    assert kml.count("<Placemark>") == 3
    assert kml.count("<altitudeMode>absolute</altitudeMode>") == 3


def test_build_kml_requires_a_planned_path():
    with pytest.raises(geo.GeoError):
        geo.build_kml("空航线", "R-002", [], default_altitude_m=None)
