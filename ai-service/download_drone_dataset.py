"""Download the China Drone subset of the public RDD2022 YOLO export.

Source: https://huggingface.co/datasets/dronefreak/RDD2022 (CC BY-SA 4.0)
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import time

import requests

REPO = "https://huggingface.co/datasets/dronefreak/RDD2022"
TREE = "https://huggingface.co/api/datasets/dronefreak/RDD2022/tree/main"
ROOT = Path(__file__).resolve().parents[1] / "training_data" / "rdd2022_china_drone"


def list_drone_files(split: str, kind: str) -> list[dict]:
    path = f"data/{kind}/{split}/shard_000"
    url = f"{TREE}/{path}"
    found = []
    while url:
        response = requests.get(url, params={"limit": 1000} if "?" not in url else None, timeout=30)
        response.raise_for_status()
        found.extend(item for item in response.json() if Path(item["path"]).name.startswith("China_Drone_")
                     and Path(item["path"]).suffix.lower() in {".jpg", ".txt"})
        url = response.links.get("next", {}).get("url")
    return found


def download(item: dict, split: str, kind: str) -> None:
    target = ROOT / kind / split / Path(item["path"]).name
    if target.is_file() and target.stat().st_size == item["size"]:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(6):
        try:
            response = requests.get(f"{REPO}/resolve/main/{item['path']}", timeout=60)
            response.raise_for_status()
            if len(response.content) != item["size"]:
                raise ValueError(f"Unexpected size: {item['path']}")
            break
        except (requests.RequestException, ValueError):
            if attempt == 5:
                raise
            time.sleep(min(16, 2 ** attempt))
    temporary = target.with_suffix(target.suffix + ".part")
    temporary.write_bytes(response.content)
    temporary.replace(target)


def main():
    work = []
    for split in ("train", "valid", "test"):
        for kind in ("images", "labels"):
            items = list_drone_files(split, kind)
            print(f"{split}/{kind}: {len(items)} files", flush=True)
            work.extend((item, split, kind) for item in items)
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(download, *entry) for entry in work]
        for index, future in enumerate(as_completed(futures), 1):
            future.result()
            if index % 250 == 0:
                print(f"downloaded {index}/{len(futures)}", flush=True)
    (ROOT / "data.yaml").write_text(
        f"path: {ROOT.as_posix()}\ntrain: images/train\nval: images/valid\ntest: images/test\n"
        "names: [longitudinal_crack, transverse_crack, alligator_crack, pothole]\n",
        encoding="utf-8",
    )
    print(f"Dataset ready: {ROOT}", flush=True)


if __name__ == "__main__":
    main()
