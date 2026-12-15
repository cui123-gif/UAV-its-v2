"""航线几何计算与校验：球面距离、里程派生、GeoJSON 与 KML 生成。

无人机 GPS 与库内坐标统一使用 WGS-84 十进制度；KML 导出供航线软件直接加载。
"""
from __future__ import annotations

import json
import math
from typing import Any, Iterable

EARTH_RADIUS_KM = 6371.0088
MAX_WAYPOINTS = 500
MIN_WAYPOINTS = 2
MAX_GEOMETRY_POINTS = 2000
MAX_ALTITUDE_M = 500.0
MAX_DWELL_S = 600
WAYPOINT_ACTIONS = ("transit", "photo", "video", "hover", "home")
ACTION_NAMES = {
    "transit": "过渡", "photo": "拍照", "video": "录像", "hover": "悬停", "home": "返航",
}


class GeoError(ValueError):
    """坐标或几何数据不合法。"""


def _finite_number(value: Any, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise GeoError(f"{label}必须是数字") from exc
    if not math.isfinite(number):
        raise GeoError(f"{label}必须是有限数字")
    return number


def haversine_km(a: dict, b: dict) -> float:
    """两点间大圆距离（公里）。"""
    lat1, lng1 = math.radians(a["lat"]), math.radians(a["lng"])
    lat2, lng2 = math.radians(b["lat"]), math.radians(b["lng"])
    central = 2 * math.asin(math.sqrt(
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    ))
    return EARTH_RADIUS_KM * central


def route_length_km(points: Iterable[dict]) -> float:
    items = list(points)
    return sum(haversine_km(items[i], items[i + 1]) for i in range(len(items) - 1))


def route_length_m(points: Iterable[dict]) -> float:
    return route_length_km(points) * 1000.0


def bearing_deg(a: dict, b: dict) -> float:
    """从 a 指向 b 的真北方位角，用于地图上标注航向。"""
    lat1, lng1 = math.radians(a["lat"]), math.radians(a["lng"])
    lat2, lng2 = math.radians(b["lat"]), math.radians(b["lng"])
    y = math.sin(lng2 - lng1) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(lng2 - lng1)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def estimate_duration_min(length_km: float, speed_ms: float | None,
                          dwell_s_total: int = 0) -> int | None:
    """按巡航速度与航点悬停时长估算总航时（分钟，向上取整）。"""
    if speed_ms is None or speed_ms <= 0:
        return None if not dwell_s_total else max(1, math.ceil(dwell_s_total / 60))
    if length_km < 0:
        raise GeoError("航程不能为负")
    seconds = length_km * 1000.0 / speed_ms + dwell_s_total
    return max(1, math.ceil(seconds / 60.0))


def validate_coordinates(lat: Any, lng: Any, label: str = "坐标") -> tuple[float, float]:
    lat_value = _finite_number(lat, f"{label}纬度")
    lng_value = _finite_number(lng, f"{label}经度")
    if not -90.0 <= lat_value <= 90.0:
        raise GeoError(f"{label}纬度需在 -90 到 90 之间")
    if not -180.0 <= lng_value <= 180.0:
        raise GeoError(f"{label}经度需在 -180 到 180 之间")
    return round(lat_value, 7), round(lng_value, 7)


def clean_waypoints(raw: Any, default_altitude_m: float | None = None) -> list[dict]:
    """规范化用户提交的航点：补齐序号、动作、悬停时长并逐点校验。"""
    if raw is None:
        raise GeoError("航点列表不能为空")
    if not isinstance(raw, list):
        raise GeoError("航点必须是数组")
    if not MIN_WAYPOINTS <= len(raw) <= MAX_WAYPOINTS:
        raise GeoError(f"航线需包含 {MIN_WAYPOINTS} 到 {MAX_WAYPOINTS} 个航点")
    cleaned: list[dict] = []
    previous: tuple[float, float] | None = None
    for position, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise GeoError(f"第 {position} 个航点格式错误")
        lat, lng = validate_coordinates(item.get("lat"), item.get("lng"), f"第 {position} 个航点")
        if previous == (lat, lng):
            raise GeoError(f"第 {position} 个航点与上一个航点重复")
        previous = (lat, lng)
        alt_raw = item.get("alt_m")
        if alt_raw is None or alt_raw == "":
            alt = round(float(default_altitude_m), 1) if default_altitude_m is not None else None
        else:
            alt = _finite_number(alt_raw, f"第 {position} 个航点高度")
            if not 0.0 <= alt <= MAX_ALTITUDE_M:
                raise GeoError(f"第 {position} 个航点高度需在 0 到 {MAX_ALTITUDE_M:g} 米之间")
            alt = round(alt, 1)
        dwell_raw = item.get("dwell_s")
        dwell = 0 if dwell_raw in (None, "") else int(_finite_number(dwell_raw, f"第 {position} 个航点悬停时长"))
        if not 0 <= dwell <= MAX_DWELL_S:
            raise GeoError(f"第 {position} 个航点悬停时长需在 0 到 {MAX_DWELL_S} 秒之间")
        action = str(item.get("action") or "transit").strip().lower()
        if action not in WAYPOINT_ACTIONS:
            raise GeoError(f"第 {position} 个航点动作仅支持 {'/'.join(WAYPOINT_ACTIONS)}")
        note = item.get("note")
        note = str(note).strip()[:100] if note not in (None, "") else None
        cleaned.append({
            "index": len(cleaned), "lat": lat, "lng": lng, "alt_m": alt,
            "action": action, "dwell_s": dwell, "note": note,
        })
    return cleaned


def derive_metrics(waypoints: list[dict] | None, speed_ms: float | None = None) -> dict:
    """由航点派生里程、航点数与预计航时；无航点时返回空值交由台账手工值兜底。"""
    if not waypoints:
        return {"distance_km": None, "waypoint_count": 0, "est_duration_min": None}
    length = round(route_length_km(waypoints), 2)
    dwell = sum(int(point.get("dwell_s") or 0) for point in waypoints)
    return {
        "distance_km": length,
        "waypoint_count": len(waypoints),
        "est_duration_min": estimate_duration_min(length, speed_ms, dwell),
    }


def annotate_waypoints(waypoints: list[dict]) -> list[dict]:
    """补齐派生字段：逐点累计里程与真北方位角。"""
    cumulative = 0.0
    out: list[dict] = []
    for index, point in enumerate(waypoints):
        item = dict(point)
        item["index"] = index
        item["cumulative_km"] = round(cumulative, 3)
        if index + 1 < len(waypoints):
            nxt = waypoints[index + 1]
            item["bearing_deg"] = round(bearing_deg(point, nxt), 1)
        else:
            item["bearing_deg"] = None
        out.append(item)
        if index + 1 < len(waypoints):
            cumulative += haversine_km(point, waypoints[index + 1])
    return out


def load_waypoints(stored: str | None) -> list[dict] | None:
    """读取库内航点 JSON；历史脏数据降级为未规划而不是抛错。"""
    if not stored:
        return None
    try:
        data = json.loads(stored)
    except (TypeError, json.JSONDecodeError):
        return None
    if not isinstance(data, list) or not data:
        return None
    try:
        waypoints = clean_waypoints(data)
    except GeoError:
        return None
    return annotate_waypoints(waypoints)


def to_geojson_line(waypoints: list[dict]) -> dict | None:
    if len(waypoints) < MIN_WAYPOINTS:
        return None
    return {
        "type": "LineString",
        "coordinates": [[point["lng"], point["lat"]] for point in waypoints],
    }


def clean_geometry(raw: Any) -> dict | None:
    """校验路段 GeoJSON：仅接受 LineString，坐标为 [lng, lat]。"""
    if raw in (None, ""):
        return None
    if not isinstance(raw, dict):
        raise GeoError("路段几何必须是 GeoJSON 对象")
    if str(raw.get("type", "")).strip() != "LineString":
        raise GeoError("路段几何仅支持 LineString")
    coordinates = raw.get("coordinates")
    if not isinstance(coordinates, list) or not MIN_WAYPOINTS <= len(coordinates) <= MAX_GEOMETRY_POINTS:
        raise GeoError(f"路段几何需包含 {MIN_WAYPOINTS} 到 {MAX_GEOMETRY_POINTS} 个坐标")
    points = []
    for position, pair in enumerate(coordinates, start=1):
        if not isinstance(pair, (list, tuple)) or len(pair) < 2:
            raise GeoError(f"路段几何第 {position} 个坐标需为 [经度, 纬度]")
        lat_ok, lng_ok = validate_coordinates(pair[1], pair[0], f"路段几何第 {position} 个坐标")
        points.append([lng_ok, lat_ok])
    return {"type": "LineString", "coordinates": points}


def geometry_to_waypoints(geometry: dict | None) -> list[dict]:
    if not isinstance(geometry, dict):
        return []
    return [
        {"lat": lat, "lng": lng, "alt_m": None, "action": "transit", "dwell_s": 0, "note": None}
        for lng, lat in geometry.get("coordinates", [])
    ]


def _escape(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def build_kml(route_name: str, route_code: str, waypoints: list[dict],
              default_altitude_m: float | None = None) -> str:
    """生成可导入航线软件的 KML：一条折线加逐点航点标注。"""
    if len(waypoints) < MIN_WAYPOINTS:
        raise GeoError("航线航点不足，无法导出 KML")
    altitude_default = float(default_altitude_m or 0.0)
    title = _escape(f"{route_code} {route_name}".strip())
    lines: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<kml xmlns="http://www.opengis.net/kml/2.2">',
        '<Document>',
        f'<name>{title}</name>',
        '<Style id="uav-route"><LineStyle><color>ff00d7ff</color><width>3</width></LineStyle>'
        '<LabelStyle><scale>0.8</scale></LabelStyle></Style>',
        f'<Placemark><name>{title}</name><styleUrl>#uav-route</styleUrl><LineString>'
        '<tessellate>1</tessellate><altitudeMode>absolute</altitudeMode><coordinates>',
    ]
    lines.append(" ".join(
        f"{point['lng']},{point['lat']},"
        f"{point.get('alt_m') if point.get('alt_m') is not None else altitude_default}"
        for point in waypoints
    ))
    lines.append("</coordinates></LineString></Placemark>")
    for point in waypoints:
        action = ACTION_NAMES.get(point.get("action"), point.get("action") or "过渡")
        altitude = point.get("alt_m")
        altitude = altitude_default if altitude is None else altitude
        description = (
            f"航点 {point['index'] + 1} · 动作 {action} · 高度 {altitude:g} m"
            f" · 累计里程 {point.get('cumulative_km', 0):g} km"
        )
        if point.get("dwell_s"):
            description += f" · 悬停 {point['dwell_s']} s"
        if point.get("note"):
            description += f" · {point['note']}"
        lines.append(
            f'<Placemark><name>{point["index"] + 1} {action}</name>'
            f'<description>{_escape(description)}</description>'
            f'<Point><altitudeMode>absolute</altitudeMode>'
            f'<coordinates>{point["lng"]},{point["lat"]},{altitude:g}</coordinates></Point></Placemark>'
        )
    lines.extend(["</Document>", "</kml>", ""])
    return "\n".join(lines)
