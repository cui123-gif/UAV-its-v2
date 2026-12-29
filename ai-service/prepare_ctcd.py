"""Prepare a prefix-disjoint CTCD tunnel lining crack dataset in YOLO format."""
import argparse
import json
import random
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from urllib.parse import quote

import cv2
import numpy as np
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

DATASET = "shiweiluo99/tunnel-crack-segmentation-dataset"
REVISION = "d7f60e61914776221f38208d5064a0246887ef4e"
SOURCE = f"https://huggingface.co/datasets/{DATASET}"
API = f"https://huggingface.co/api/datasets/{DATASET}"
CLASS_NAME = "tunnel_lining_crack"
SPLIT_SEED = 20261123
THREAD_LOCAL = threading.local()


def session() -> requests.Session:
    if not hasattr(THREAD_LOCAL, "session"):
        client = requests.Session()
        client.mount("https://", HTTPAdapter(max_retries=Retry(
            total=3, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504),
        )))
        THREAD_LOCAL.session = client
    return THREAD_LOCAL.session


def list_source_files() -> tuple[dict, dict]:
    response = session().get(f"{API}/tree/{REVISION}", params={"recursive": "true"}, timeout=30)
    response.raise_for_status()
    images, masks = {}, {}
    for item in response.json():
        remote = PurePosixPath(item["path"])
        if remote.suffix.lower() != ".bmp":
            continue
        source_dir = remote.parent.name
        key = (source_dir.removesuffix("annot"), remote.stem)
        table = masks if source_dir.endswith("annot") else images
        table[key] = (remote.as_posix(), item["size"])
    if images.keys() != masks.keys() or len(images) != 292:
        raise ValueError("CTCD image/mask manifest is incomplete")
    return images, masks


def parent_prefix(stem: str) -> str:
    return stem.rsplit("-", 1)[0]


def assign_splits(images: dict, seed: int) -> tuple[dict, list[str]]:
    source_test_groups = {parent_prefix(stem) for split, stem in images if split == "val"}
    source_train_groups = {parent_prefix(stem) for split, stem in images if split == "train"}
    excluded = sorted(source_train_groups & source_test_groups)
    train_groups = sorted(source_train_groups - source_test_groups)
    random.Random(seed).shuffle(train_groups)
    valid_groups = set(train_groups[:max(1, round(len(train_groups) * 0.15))])
    assignments = {}
    for split, stem in images:
        group = parent_prefix(stem)
        if split == "val":
            assignments[split, stem] = "test"
        elif group not in source_test_groups:
            assignments[split, stem] = "valid" if group in valid_groups else "train"
    return assignments, excluded


def load_bmp(entry: tuple[str, int], cache: Path) -> np.ndarray:
    remote, expected_size = entry
    path = cache / Path(remote)
    if not path.exists() or path.stat().st_size != expected_size:
        response = session().get(f"{SOURCE}/resolve/{REVISION}/{quote(remote)}", timeout=45)
        response.raise_for_status()
        data = response.content
        if len(data) != expected_size:
            raise ValueError(f"Unexpected download size for {remote}")
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".partial")
        partial.write_bytes(data)
        partial.replace(path)
    pixels = cv2.imdecode(np.frombuffer(path.read_bytes(), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if pixels is None:
        raise ValueError(f"Cannot decode {remote}")
    return pixels


def write_sample(image_file, mask_file, cache, output, split, stem):
    image = load_bmp(image_file, cache)
    mask = load_bmp(mask_file, cache)
    if image.shape != mask.shape:
        raise ValueError(f"Unexpected mask shape for {stem}")
    if not np.isin(mask, (0, 255)).all():
        return None
    height, width = mask.shape
    x, y, box_width, box_height = cv2.boundingRect(mask)
    label = ""
    if box_width and box_height:
        box = ((x + box_width / 2) / width, (y + box_height / 2) / height,
               box_width / width, box_height / height)
        label = "0 " + " ".join(f"{value:.6f}" for value in box) + "\n"
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise ValueError(f"Cannot encode {stem}")
    (output / "images" / split / f"ctcd_{stem}.png").write_bytes(encoded.tobytes())
    (output / "labels" / split / f"ctcd_{stem}.txt").write_text(label, encoding="utf-8")
    return bool(label)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    project_data = Path(__file__).resolve().parents[1] / "training_data"
    parser.add_argument("--output", type=Path, default=project_data / "ctcd_tunnel_yolo")
    parser.add_argument("--cache", type=Path, default=project_data / "ctcd_source")
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()
    output = args.output.resolve()
    manifest, masks = list_source_files()
    assignments, excluded = assign_splits(manifest, SPLIT_SEED)
    counts = {split: {"images": 0, "objects": 0} for split in ("train", "valid", "test")}
    for split in counts:
        for folder in ("images", "labels"):
            (output / folder / split).mkdir(parents=True, exist_ok=True)
    nonbinary_masks = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = [(key[1], split, pool.submit(write_sample, manifest[key], masks[key], args.cache,
                                           output, split, key[1]))
                for key, split in assignments.items()]
        for index, (stem, split, result) in enumerate(jobs, start=1):
            positive = result.result()
            if positive is None:
                nonbinary_masks.append(stem)
            else:
                counts[split]["objects"] += positive
                counts[split]["images"] += 1
            if index % 25 == 0:
                print(f"Processed {index}/{len(jobs)} CTCD samples", flush=True)
    (output / "data.yaml").write_text(
        f"path: {json.dumps(output.as_posix())}\ntrain: images/train\nval: images/valid\n"
        f"test: images/test\nnames:\n  0: {CLASS_NAME}\n", encoding="utf-8",
    )
    summary = {
        "source": SOURCE,
        "revision": REVISION,
        "paper": "https://doi.org/10.1155/stc/6269747",
        "attribution": "Luo, Xie, Zhou, Zeng & Guo (2025), Complex Tunnel Crack Dataset",
        "license": "CC BY 4.0",
        "class": CLASS_NAME,
        "conversion": "Tight extent of all annotated crack pixels per crop, expressed as one YOLO box.",
        "split": "Publisher validation is used as test. Training crops sharing a test prefix "
                 "are excluded, then training/validation are split by remaining filename prefixes. "
                 "Independent tunnels cannot be verified from the released filenames.",
        "seed": SPLIT_SEED,
        "excluded_cross_split_prefixes": excluded,
        "excluded_cross_split_images": len(manifest) - len(assignments),
        "excluded_nonbinary_masks": nonbinary_masks,
        "counts": counts,
    }
    (output / "source.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
