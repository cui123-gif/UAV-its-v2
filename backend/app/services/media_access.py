"""Short-lived, image-scoped URLs for browser image elements.

local: 自实现 HMAC-SHA256 签名 URL，走后端 FileResponse。
obs: 直接返回 OBS 预签名 URL，前端直连对象存储。
"""
import hashlib
import hmac
import time
from urllib.parse import quote

from app.core.config import get_settings
from app.services import obs

URL_LIFETIME_SECONDS = 300


def _signature(storage_path: str, expires: int) -> str:
    message = f"{storage_path}\n{expires}".encode("utf-8")
    secret = get_settings().jwt_secret.encode("utf-8")
    return hmac.new(secret, message, hashlib.sha256).hexdigest()


def signed_image_url(storage_path: str) -> str:
    if obs.is_enabled():
        return obs.presigned_get_url(storage_path, URL_LIFETIME_SECONDS)
    expires = int(time.time()) + URL_LIFETIME_SECONDS
    signature = _signature(storage_path, expires)
    return f"/uploads/{quote(storage_path, safe='/')}?expires={expires}&signature={signature}"


def valid_image_signature(storage_path: str, expires_raw: str, signature: str) -> bool:
    try:
        expires = int(expires_raw)
    except (TypeError, ValueError):
        return False
    if expires < time.time() or expires > time.time() + URL_LIFETIME_SECONDS:
        return False
    return hmac.compare_digest(signature, _signature(storage_path, expires))
