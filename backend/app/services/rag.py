"""知识库检索（RAG）：成因分析、处置对策、预算估算。

数据来自 backend/knowledge/{causes,budget,specs}.json —— 真实的养护领域知识，
不是模型生成，也不是随机拼装：检索不到对应类别时如实返回空，不编造。
"""
import json
from functools import lru_cache

from app.core.config import get_settings

settings = get_settings()

# 本系统类别 -> 知识库类别
CLS_TO_KB = {
    "rock": "rock", "fallen_tree": "obstacle", "deposit": "slope",
    "water": "water", "ice_snow": "ice", "surface_damage": "damage",
    "longitudinal_crack": "damage", "transverse_crack": "damage",
    "alligator_crack": "damage", "pothole": "damage",
    "slope_disease": "slope", "tunnel_disease": "tunnel",
}


@lru_cache
def _load(name: str) -> dict:
    path = settings.knowledge_path / f"{name}.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def lookup_cause(cls: str) -> dict | None:
    """按检测类别检索成因与对策。"""
    kb = CLS_TO_KB.get(cls, cls)
    for e in _load("causes").get("entries", []):
        if e.get("cls") == kb:
            return e
    # 退化为关键词匹配
    for e in _load("causes").get("entries", []):
        if cls in (e.get("keywords") or []):
            return e
    return None


def lookup_budget(cls: str) -> list[dict]:
    kb = CLS_TO_KB.get(cls, cls)
    return [i for i in _load("budget").get("items", []) if i.get("cls") == kb]


def lookup_spec(cls: str) -> list[dict]:
    kb = CLS_TO_KB.get(cls, cls)
    data = _load("specs")
    items = data.get("items") or data.get("entries") or []
    return [i for i in items if i.get("cls") == kb]


def build_advice(cls: str) -> tuple[str, str, float | None]:
    """返回 (成因分析文本, 处置建议文本, 估算单价参考)。检索不到时返回空串。"""
    entry = lookup_cause(cls)
    if not entry:
        return "", "", None
    cause = "；".join(entry.get("causes", [])[:5])
    weather = "、".join(entry.get("weather", [])[:3])
    cause_text = f"{entry.get('name', cls)}成因：{cause}"
    if weather:
        cause_text += f"。易发天气：{weather}"

    measures = "；".join(entry.get("counter_measures", [])[:4])
    suggestion = f"处置对策：{measures}"

    budgets = lookup_budget(cls)
    est = None
    if budgets:
        est = float(budgets[0].get("unit_price") or 0)
        suggestion += f"。参考单价：{budgets[0].get('name')} {est}{_load('budget').get('unit', '')}"
    specs = lookup_spec(cls)
    if specs:
        suggestion += f"。规范依据：{specs[0].get('name', '')}"
    return cause_text, suggestion, est
