"""Install the pinned MIT road-damage ONNX model with integrity validation."""
import hashlib
from pathlib import Path
from urllib.request import urlopen

URL = "https://vivekvagale.github.io/road-hazard/models/yolo11n.onnx"
SIZE = 10607022
SHA256 = "a93a8e1735aaf6cd502d13be54684b6335eb8cca1eec270d053e43550531e1f9"
DEFAULT_PATH = Path(__file__).resolve().parents[1] / "weights" / "uav_its.onnx"


def download_model(destination: Path = DEFAULT_PATH, opener=urlopen) -> Path:
    destination = Path(destination)
    if destination.exists() and destination.stat().st_size == SIZE and hashlib.sha256(destination.read_bytes()).hexdigest() == SHA256:
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    digest = hashlib.sha256()
    count = 0
    try:
        with opener(URL) as response, temporary.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
                digest.update(chunk)
                count += len(chunk)
        if count != SIZE or digest.hexdigest() != SHA256:
            raise ValueError("模型大小或 SHA-256 与固定版本不符")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


if __name__ == "__main__":
    path = download_model()
    print(f"Verified model: {path} ({path.stat().st_size} bytes, SHA-256 {SHA256})")
