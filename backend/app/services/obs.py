"""华为云 OBS 对象存储抽象层（通过 S3 兼容接口，boto3）。

storage_backend=obs 时启用，否则业务回退本地磁盘。
object key = {obs_prefix}/{storage_path}，库内仍只存 storage_path，切换 backend 无需迁移。
"""
from functools import lru_cache

from app.core.config import get_settings


@lru_cache
def _client():
    import boto3
    from botocore.client import Config
    s = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=s.obs_endpoint,
        aws_access_key_id=s.obs_ak,
        aws_secret_access_key=s.obs_sk,
        region_name=s.obs_region,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def _full_key(storage_path: str) -> str:
    return f"{get_settings().obs_prefix}/{storage_path}"


def is_enabled() -> bool:
    return get_settings().storage_backend.strip().lower() == "obs"


def put_object(storage_path: str, data: bytes, content_type: str = "application/octet-stream") -> None:
    s = get_settings()
    _client().put_object(Bucket=s.obs_bucket, Key=_full_key(storage_path),
                         Body=data, ContentType=content_type)


def upload_fileobj(storage_path: str, fileobj, content_type: str = "application/octet-stream") -> None:
    s = get_settings()
    _client().upload_fileobj(Fileobj=fileobj, Bucket=s.obs_bucket, Key=_full_key(storage_path),
                             ExtraArgs={"ContentType": content_type})


def delete_object(storage_path: str) -> None:
    s = get_settings()
    _client().delete_object(Bucket=s.obs_bucket, Key=_full_key(storage_path))


def presigned_get_url(storage_path: str, expires: int = 300) -> str:
    s = get_settings()
    return _client().generate_presigned_url(
        "get_object",
        Params={"Bucket": s.obs_bucket, "Key": _full_key(storage_path)},
        ExpiresIn=expires,
    )


def object_exists(storage_path: str) -> bool:
    s = get_settings()
    try:
        _client().head_object(Bucket=s.obs_bucket, Key=_full_key(storage_path))
        return True
    except Exception:
        return False