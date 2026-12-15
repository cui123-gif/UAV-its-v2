"""系统运行参数的唯一定义与读取入口。

约定：
1. PARAM_SPECS 是参数键、类型、区间、默认值与生效范围的唯一事实来源，初始化与接口都由此派生。
2. 读取函数在参数缺失或值非法时返回 None，由调用方回退环境变量；门槛类函数回退规格默认值。
3. 只登记确实被业务代码消费的参数，且必须写明 consumers，避免出现"改了不生效"的假配置。
"""
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.redis_client import get_redis, _key
from app.models import SysParam

settings = get_settings()

PARAM_CACHE_TTL = 300


def invalidate_cache(key: str | None = None) -> None:
    r = get_redis()
    if r is None:
        return
    if key:
        r.delete(_key(f"param:{key}"))
    else:
        prefix = _key("param:")
        for k in r.scan_iter(f"{prefix}*"):
            r.delete(k)

PARAM_SPECS: dict[str, dict] = {
    "conf_threshold": {
        "type": "float", "min": 0.0, "max": 0.95, "step": 0.05, "unit": "",
        "default": "0",
        "description": "AI 检测置信度阈值（0 表示沿用模型逐类阈值）",
        "effect": "影像与视频推理请求的 conf 覆盖值；为 0 时不覆盖，由 ai-service 按模型内置逐类阈值过滤",
        "consumers": "api/detections.py、services/video_inspection.py",
    },
    "iou_threshold": {
        "type": "float", "min": 0.05, "max": 0.95, "step": 0.05, "unit": "",
        "default": "0.45",
        "description": "NMS 交并比阈值",
        "effect": "推理请求的非极大值抑制阈值；请求显式传 iou 时以请求为准",
        "consumers": "api/detections.py、services/video_inspection.py",
    },
    "image_max_mb": {
        "type": "int", "min": 1, "max": 1024, "step": 1, "unit": "MB",
        "default": "50", "env": "image_max_mb",
        "description": "单张影像上传上限(MB)",
        "effect": "影像上传接口的大小校验与 413 文案；参数缺失时回退环境变量 IMAGE_MAX_MB",
        "consumers": "services/storage.py",
    },
    "video_max_mb": {
        "type": "int", "min": 1, "max": 8192, "step": 1, "unit": "MB",
        "default": "1024", "env": "video_max_mb",
        "description": "单个视频上传上限(MB)",
        "effect": "视频上传接口的大小校验与 413 文案；参数缺失时回退环境变量 VIDEO_MAX_MB",
        "consumers": "api/video_inspections.py、services/video_storage.py",
    },
    "level_review_required": {
        "type": "int", "min": 1, "max": 4, "step": 1, "unit": "级",
        "default": "3",
        "description": "该等级及以上必须人工复核",
        "effect": "达到该危害等级且仍待复核的病害不允许创建处置工单",
        "consumers": "api/orders.py",
    },
    "log_retention_months": {
        "type": "int", "min": 1, "max": 120, "step": 1, "unit": "月",
        "default": "6",
        "description": "操作日志保留月数",
        "effect": "应用启动与管理端手动清理时，删除超过保留期的审计日志",
        "consumers": "services/log_retention.py、api/system.py",
    },
    "vlm_screen_max_frames": {
        "type": "int", "min": 1, "max": 60, "step": 1, "unit": "帧",
        "default": "60", "env": "vlm_screen_max_frames",
        "description": "长尾筛查最多送审帧数",
        "effect": "POST /api/ai/screen 的抽帧上限；请求显式传 max_frames 时以请求为准",
        "consumers": "api/ai.py、services/screening_sample.py",
    },
    "vlm_screen_interval_seconds": {
        "type": "float", "min": 2.0, "max": 30.0, "step": 0.5, "unit": "秒",
        "default": "2.0", "env": "vlm_screen_interval_seconds",
        "description": "长尾筛查抽帧最小间隔",
        "effect": "POST /api/ai/screen 的相邻候选帧最小时间差",
        "consumers": "api/ai.py、services/screening_sample.py",
    },
    "vlm_review_conf_min": {
        "type": "float", "min": 0.0, "max": 0.5, "step": 0.05, "unit": "",
        "default": "0.25", "env": "vlm_review_conf_min",
        "description": "疑难复核置信区间下限",
        "effect": "POST /api/ai/verify 仅复判置信度落在此区间内的检测",
        "consumers": "api/ai.py",
    },
    "vlm_review_conf_max": {
        "type": "float", "min": 0.25, "max": 0.95, "step": 0.05, "unit": "",
        "default": "0.5", "env": "vlm_review_conf_max",
        "description": "疑难复核置信区间上限",
        "effect": "POST /api/ai/verify 仅复判置信度落在此区间内的检测",
        "consumers": "api/ai.py",
    },
    "vlm_cache_ttl_days": {
        "type": "int", "min": 1, "max": 30, "step": 1, "unit": "天",
        "default": "7", "env": "vlm_cache_ttl_days",
        "description": "VLM 判定缓存 TTL",
        "effect": "Redis 判定缓存键的过期时间；Redis 不可用时跳过缓存",
        "consumers": "services/vlm_judge.py",
    },
    "hard_example_retrain_threshold": {
        "type": "int", "min": 10, "max": 1000, "step": 10, "unit": "条",
        "default": "50", "env": "hard_example_retrain_threshold",
        "description": "难例重训门槛数量",
        "effect": "某类难例达此数量时提示可触发小模型重训",
        "consumers": "services/hard_example.py",
    },
}


def spec_of(key: str) -> dict:
    return PARAM_SPECS.get(key, {})


def default_params() -> dict[str, tuple[str, str]]:
    """供初始化使用的 {键: (默认值, 说明)}，大小上限取当前环境变量。"""
    out: dict[str, tuple[str, str]] = {}
    for key, item in PARAM_SPECS.items():
        value = str(getattr(settings, item["env"])) if item.get("env") else item["default"]
        out[key] = (value, item["description"])
    return out


def _parse(raw: str, is_int: bool) -> int | float | None:
    try:
        return int(raw) if is_int else float(raw)
    except ValueError:
        return None


def number(db: Session, key: str) -> int | float | None:
    """读取数值参数；未登记、缺失或越界一律返回 None，不猜测。"""
    item = spec_of(key)
    if item.get("type") not in ("int", "float"):
        return None
    r = get_redis()
    cache_key = _key(f"param:{key}") if r is not None else None
    if cache_key:
        cached = r.get(cache_key)
        if cached is not None:
            value = _parse(cached, item["type"] == "int")
            if value is not None and value >= item["min"] and value <= item["max"]:
                return value
    row = db.get(SysParam, key)
    raw = (row.param_value or "").strip() if row else ""
    if not raw:
        return None
    value = _parse(raw, item["type"] == "int")
    if value is None or value < item["min"] or value > item["max"]:
        return None
    if cache_key:
        r.setex(cache_key, PARAM_CACHE_TTL, str(value))
    return value


def threshold(db: Session, key: str, fallback: int) -> int:
    value = number(db, key)
    return int(value) if isinstance(value, (int, float)) else fallback


def detect_thresholds(db: Session, conf: float | None = None,
                      iou: float | None = None) -> tuple[float | None, float]:
    """推理阈值优先级：请求显式值 > 系统参数 > 规格默认；conf 为 0 视为不覆盖。"""
    resolved_conf = conf if conf is not None else number(db, "conf_threshold")
    resolved_iou = iou if iou is not None else number(db, "iou_threshold")
    if resolved_iou is None:
        resolved_iou = float(spec_of("iou_threshold")["default"])
    return (resolved_conf or None, float(resolved_iou))


def normalize(key: str, raw: str) -> str:
    """校验并归一化写入值；不合法时抛 ValueError，由接口层转成 400。"""
    item = spec_of(key)
    if not item:
        raise ValueError(f"参数 {key} 未接入运行逻辑，不允许配置")
    value = (raw or "").strip()
    if not value:
        raise ValueError(f"{item['description']} 不能为空")
    if item["type"] in ("int", "float"):
        parsed = _parse(value, item["type"] == "int")
        if parsed is None:
            kind = "整数" if item["type"] == "int" else "小数"
            raise ValueError(f"{item['description']} 必须是{kind}")
        if parsed < item["min"] or parsed > item["max"]:
            unit = item["unit"] or ""
            raise ValueError(
                f"{item['description']} 必须在 {item['min']}{unit} ~ {item['max']}{unit} 之间")
        value = str(int(parsed)) if item["type"] == "int" else value
    if len(value) > 255:
        raise ValueError("参数值过长（上限 255 字符）")
    return value


def catalog(db: Session) -> list[dict]:
    """参数台账：规格元数据 + 当前生效值 + 取值来源，供管理端展示。"""
    rows = {row.param_key: row for row in db.query(SysParam).all()}
    out: list[dict] = []
    for key, item in PARAM_SPECS.items():
        row = rows.pop(key, None)
        stored = number(db, key)
        env_fallback = str(getattr(settings, item["env"])) if item.get("env") else None
        effective = ("%d" % stored if item["type"] == "int" else "%g" % stored
                     ) if stored is not None else (env_fallback or item["default"])
        if stored is not None:
            source = "系统参数"
        elif env_fallback is not None:
            source = f"环境变量回退（{key.upper()}）"
        else:
            source = "默认值"
        out.append({
            "param_key": key,
            "param_value": row.param_value if row else None,
            "description": item["description"],
            "updated_by": row.updated_by if row else None,
            "updated_at": row.updated_at if row else None,
            "type": item["type"],
            "unit": item["unit"],
            "min": item["min"],
            "max": item["max"],
            "step": item["step"],
            "default": item["default"],
            "effect": item["effect"],
            "consumers": item["consumers"],
            "effective_value": effective,
            "value_source": source,
        })
    for key, row in rows.items():  # 历史遗留参数原样展示，标记未接入
        out.append({**row.to_dict(), "type": "text", "unit": "", "effect": "",
                    "consumers": "", "effective_value": row.param_value,
                    "value_source": "未接入运行逻辑（只读登记）"})
    return out
