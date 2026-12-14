"""AI 推理服务客户端（httpx）。

无权重时 ai-service 返回 503，此处原样上抛为 HTTPException(503)，由前端明确提示，不做任何伪造兜底。
"""
import httpx
from fastapi import HTTPException

from app.core.config import get_settings

settings = get_settings()
TIMEOUT = 30.0


def health() -> dict:
    # Vision service is an internal/local hop. Never send it through a workstation proxy.
    with httpx.Client(timeout=5.0, trust_env=False) as c:
        r = c.get(f"{settings.ai_service_url}/health")
        r.raise_for_status()
        return r.json()


def detect_image(storage_abs_path: str, conf: float = 0.15, iou: float = 0.45) -> list[dict]:
    """对单张影像做推理，返回 detections 列表：[{cls, conf, bbox:[x,y,w,h], category}]。"""
    with open(storage_abs_path, "rb") as f:
        files = {"file": (storage_abs_path.split("/")[-1], f.read())}
    try:
        with httpx.Client(timeout=TIMEOUT, trust_env=False) as c:
            r = c.post(f"{settings.ai_service_url}/detect",
                       files=files, data={"conf": conf, "iou": iou})
    except httpx.RequestError as e:
        raise HTTPException(503, f"AI 推理服务不可达：{e}") from e
    if r.status_code == 503:
        raise HTTPException(503, r.json().get("detail", "模型未加载，无法执行检测"))
    if r.status_code >= 400:
        raise HTTPException(r.status_code, f"推理失败：{r.text[:200]}")
    return r.json().get("detections", [])
