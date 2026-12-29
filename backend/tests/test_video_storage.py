import io
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, UploadFile

from app.services import video_storage


def upload(name: str, data: bytes, content_type: str) -> UploadFile:
    return UploadFile(filename=name, file=io.BytesIO(data), headers={"content-type": content_type})


@pytest.mark.parametrize(
    ("name", "mime", "fmt"),
    [("a.mp4", "video/mp4", "MP4"), ("a.mov", "video/quicktime", "MOV"),
     ("a.avi", "video/x-msvideo", "AVI"), ("a.mkv", "video/x-matroska", "MKV")],
)
def test_save_video_upload_streams_supported_formats_to_private_storage(tmp_path, monkeypatch, name, mime, fmt):
    monkeypatch.setattr(video_storage, "settings", SimpleNamespace(
        video_private_path=tmp_path, video_max_mb=2,
    ))
    data = b"real-video-bytes"

    stored = video_storage.save_video_upload(upload(name, data, mime), "TASK/../SAFE")

    saved = (tmp_path / stored.storage_path).resolve()
    assert saved.is_relative_to(tmp_path.resolve())
    assert saved.read_bytes() == data
    assert stored.format == fmt
    assert stored.size_bytes == len(data)
    assert stored.checksum == "c986372cb64bb5d854d6d97a58e6a893564850db144f18b23daea00fcb72d5a5"


@pytest.mark.parametrize(
    ("name", "mime"),
    [("flight.jpg", "video/mp4"), ("flight.mp4", "image/jpeg"), ("flight.exe", "application/octet-stream")],
)
def test_save_video_upload_rejects_unsupported_or_mismatched_type(tmp_path, monkeypatch, name, mime):
    monkeypatch.setattr(video_storage, "settings", SimpleNamespace(
        video_private_path=tmp_path, video_max_mb=2,
    ))

    with pytest.raises(HTTPException) as exc:
        video_storage.save_video_upload(upload(name, b"not-empty", mime), "TASK-1")

    assert exc.value.status_code == 400
    assert list(tmp_path.rglob("*")) == []


def test_save_video_upload_rejects_empty_file_and_cleans_temporary_file(tmp_path, monkeypatch):
    monkeypatch.setattr(video_storage, "settings", SimpleNamespace(
        video_private_path=tmp_path, video_max_mb=2,
    ))

    with pytest.raises(HTTPException) as exc:
        video_storage.save_video_upload(upload("empty.mp4", b"", "video/mp4"), "TASK-1")

    assert exc.value.status_code == 400
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_save_video_upload_enforces_limit_while_streaming_and_removes_partial_file(tmp_path, monkeypatch):
    monkeypatch.setattr(video_storage, "settings", SimpleNamespace(
        video_private_path=tmp_path, video_max_mb=1,
    ))

    with pytest.raises(HTTPException) as exc:
        video_storage.save_video_upload(
            upload("large.mp4", b"x" * (1024 * 1024 + 1), "video/mp4"), "TASK-1"
        )

    assert exc.value.status_code == 413
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_delete_private_video_refuses_paths_outside_private_root(tmp_path, monkeypatch):
    monkeypatch.setattr(video_storage, "settings", SimpleNamespace(video_private_path=tmp_path))
    outside = tmp_path.parent / "outside.mp4"
    outside.write_bytes(b"keep")

    with pytest.raises(ValueError):
        video_storage.delete_private_video(str(outside))

    assert outside.exists()
