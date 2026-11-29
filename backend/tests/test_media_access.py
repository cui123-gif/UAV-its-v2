"""Uploaded inspection images are private even when browsers use image URLs."""
from urllib.parse import parse_qs, urlsplit

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.models import Image


def test_image_url_is_scoped_signed_and_expires(tmp_path, monkeypatch):
    from app.api import media

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    db = Session()
    image = Image(id=1, filename="frame.jpg", storage_path="task/frame.jpg",
                  format="JPEG", size_bytes=4, detect_status="detected")
    db.add(image)
    db.commit()
    (tmp_path / "task").mkdir()
    (tmp_path / "task" / "frame.jpg").write_bytes(b"test")
    monkeypatch.setattr(media, "settings", type("Settings", (), {"upload_path": tmp_path})())

    app = FastAPI()
    app.include_router(media.router)
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)
    url = image.to_dict()["url"]
    parsed = urlsplit(url)
    params = parse_qs(parsed.query)

    assert client.get(parsed.path).status_code == 403
    assert client.get(url).status_code == 200
    assert client.get(url).content == b"test"
    assert client.get(parsed.path.replace("frame.jpg", "other.jpg") + "?" + parsed.query).status_code == 403
    assert client.get(parsed.path, params={"expires": "1", "signature": params["signature"][0]}).status_code == 403
