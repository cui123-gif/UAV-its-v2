"""ROI 裁剪与影像摘要工具。

从原始影像按 bbox 裁剪局部，长边上限缩放，JPEG base64 编码，
SHA-256 摘要作为缓存键。裁剪图不落库，仅内存传递。
"""
import base64
import hashlib
import io

from PIL import Image

from app.core.config import get_settings


def crop_roi(
    image_bytes: bytes,
    bbox: list[float],
    max_side: int | None = None,
) -> tuple[str, str]:
    """Crop ROI from image bytes by normalized bbox [x, y, w, h].

    Returns (jpeg_base64, sha256_checksum). Raises ValueError on invalid input.
    """
    if len(bbox) != 4:
        raise ValueError("bbox 必须为 [x, y, w, h] 四元素")
    settings = get_settings()
    max_side = max_side or settings.vlm_roi_max_side

    img = Image.open(io.BytesIO(image_bytes))
    width, height = img.size
    x, y, w, h = bbox
    if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > 1.001 or y + h > 1.001:
        raise ValueError("bbox 归一化坐标越界")

    crop = img.crop((
        int(x * width), int(y * height),
        int((x + w) * width), int((y + h) * height),
    ))
    if crop.size[0] < 2 or crop.size[1] < 2:
        raise ValueError("裁剪区域过小")

    long_side = max(crop.size)
    if long_side > max_side:
        scale = max_side / long_side
        crop = crop.resize(
            (int(crop.size[0] * scale), int(crop.size[1] * scale)),
            Image.LANCZOS,
        )

    buf = io.BytesIO()
    crop.convert("RGB").save(buf, format="JPEG", quality=90)
    data = buf.getvalue()
    b64 = base64.b64encode(data).decode("ascii")
    checksum = hashlib.sha256(data).hexdigest()
    return b64, checksum


def crop_full_frame(image_bytes: bytes, max_side: int | None = None) -> tuple[str, str]:
    """Crop/scale full frame (no bbox) — used for screening whole frames."""
    return crop_roi(image_bytes, [0.0, 0.0, 1.0, 1.0], max_side=max_side)