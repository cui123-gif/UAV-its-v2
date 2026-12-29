"""AI 推理服务客户端（httpx）。

无权重时 ai-service 返回 503，此处原样上抛为 HTTPException(503)，由前端明确提示，不做任何伪造兜底。
"""
import logging
from time import perf_counter

import httpx
from fastapi import HTTPException

from app.core.config import get_settings
from app.core.diagnostics import correlation_headers

settings = get_settings()
TIMEOUT = 30.0
logger = logging.getLogger(__name__)


def health(timeout: float = 5.0) -> dict:
    # Vision service is an internal/local hop. Never send it through a workstation proxy.
    with httpx.Client(timeout=timeout, trust_env=False) as c:
        r = c.get(f"{settings.ai_service_url}/health")
        r.raise_for_status()
        return r.json()


def model_available() -> bool:
    try:
        return health(timeout=2.0).get("model_loaded") is True
    except (httpx.HTTPError, ValueError):
        return False


def _post_inference(client: httpx.Client, route: str, **kwargs) -> httpx.Response:
    started = perf_counter()
    status = 503
    try:
        response = client.post(f"{settings.ai_service_url}{route}", headers=correlation_headers(), **kwargs)
        status = response.status_code
        return response
    finally:
        logger.info("ai_inference", extra={"route": route, "status": status,
                                          "duration_seconds": perf_counter() - started})


def detect_image(storage_abs_path: str, conf: float | None = None, iou: float = 0.45) -> list[dict]:
    """对单张影像做推理，返回 detections 列表：[{cls, conf, bbox:[x,y,w,h], category}]。"""
    with open(storage_abs_path, "rb") as f:
        data = f.read()
    return detect_jpeg(data, conf=conf, iou=iou)


def _threshold_params(conf: float | None, iou: float) -> dict:
    return {"iou": iou} if conf is None else {"conf": conf, "iou": iou}


def detect_jpeg(data: bytes, conf: float | None = None, iou: float = 0.45) -> list[dict]:
    """Send an encoded video frame directly, without a temporary disk file."""
    try:
        with httpx.Client(timeout=TIMEOUT, trust_env=False) as c:
            r = _post_inference(c, "/detect",
                       files={"file": ("frame.jpg", data, "image/jpeg")},
                       data=_threshold_params(conf, iou))
    except httpx.RequestError as e:
        raise HTTPException(503, f"AI 推理服务不可达：{e}") from e
    if r.status_code == 503:
        raise HTTPException(503, r.json().get("detail", "模型未加载，无法执行检测"))
    if r.status_code >= 400:
        raise HTTPException(r.status_code, f"推理失败：{r.text[:200]}")
    return r.json().get("detections", [])


def detect_jpegs(frames: list[bytes], conf: float | None = None,
                 iou: float = 0.45, client: httpx.Client | None = None) -> list[list[dict]]:
    """Detect an ordered batch of video frames in one internal request."""
    if not 1 <= len(frames) <= 8:
        raise ValueError("video batch must contain 1 to 8 frames")
    files = [("files", (f"frame-{index}.jpg", frame, "image/jpeg"))
             for index, frame in enumerate(frames)]
    params = _threshold_params(conf, iou)
    try:
        if client is None:
            with video_client() as one_shot_client:
                response = _post_inference(one_shot_client, "/detect-batch", files=files,
                                                data=params)
        else:
            response = _post_inference(client, "/detect-batch", files=files,
                                   data=params)
    except httpx.RequestError as exc:
        raise HTTPException(503, f"AI 推理服务不可达：{exc}") from exc
    if response.status_code == 503:
        raise HTTPException(503, response.json().get("detail", "模型未加载，无法执行检测"))
    if response.status_code >= 400:
        raise HTTPException(response.status_code, f"批量推理失败：{response.text[:200]}")
    results = response.json().get("results")
    if not isinstance(results, list) or len(results) != len(frames):
        raise HTTPException(503, "批量推理返回的帧数不匹配")
    return results


def video_client() -> httpx.Client:
    """Keep one local HTTP connection alive for an entire video job."""
    return httpx.Client(timeout=TIMEOUT, trust_env=False)
