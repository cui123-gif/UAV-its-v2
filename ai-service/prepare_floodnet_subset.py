"""Merge manually segmented FloodNet roads into the local RDD2022 YOLO dataset.

FloodNet source and license: https://github.com/BinaLab/FloodNet-Supervised_v1.0
Use the supervised archive with labels in all three publisher-defined splits.
"""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import cv2
import numpy as np


RDD_CLASSES = ["longitudinal_crack", "transverse_crack", "alligator_crack", "pothole"]
FLOODED_ROAD = 3
CLEAR_ROAD = 4
WATER_INDEX = len(RDD_CLASSES)
SPLIT_LIMITS = {"train": (50, 150), "val": (20, 40), "test": (20, 40)}


def flood_boxes(mask):
    """Return normalized YOLO boxes, or None if road water is too small to annotate."""
    if mask.ndim != 2 or mask.dtype.kind not in "iu" or mask.min() < 0 or mask.max() > 9:
        raise ValueError("Expected a single-channel FloodNet mask of class indices 0 through 9")
    flooded = (mask == FLOODED_ROAD).astype(np.uint8)
    if not flooded.any():
        return []

    _, _, stats, _ = cv2.connectedComponentsWithStats(flooded, connectivity=8)
    height, width = mask.shape
    minimum_area = max(16, round(height * width * 0.0001))
    return [
        ((x + w / 2) / width, (y + h / 2) / height, w / width, h / height)
        for x, y, w, h, area in stats[1:]
        if area >= minimum_area and min(w, h) >= 3
    ] or None


def select_floodnet(archive):
    from PIL import Image

    used_ids = set()
    files = archive.namelist()
    samples = {}
    for split, (minimum, limit) in SPLIT_LIMITS.items():
        pattern = re.compile(rf"{split}/{split}-label-img/(\d+)_lab\.png")
        candidates = []
        for name in files:
            match = pattern.fullmatch(name)
            if match:
                image_id = match.group(1)
                if image_id in used_ids:
                    raise ValueError(f"FloodNet image ID repeats across splits: {image_id}")
                used_ids.add(image_id)
                candidates.append((image_id, name))

        positive, negative = [], []
        candidates.sort(key=lambda item: hashlib.sha256(item[0].encode()).digest())
        for image_id, mask_name in candidates:
            with Image.open(BytesIO(archive.read(mask_name))) as image:
                mask = np.asarray(image)
            boxes = flood_boxes(mask)
            if boxes:
                positive.append((image_id, boxes, mask.shape))
            elif boxes == [] and np.any(mask == CLEAR_ROAD):
                negative.append((image_id, boxes, mask.shape))
            if len(positive) >= limit and len(negative) >= limit:
                break

        if len(positive) < minimum or len(negative) < minimum:
            raise ValueError(f"FloodNet {split} has only {len(positive)} positive and {len(negative)} clear-road images")
        samples[split] = positive[:limit] + negative[:limit]
    return samples


def merge(rdd_yaml, flood_zip, output):
    from PIL import Image

    from training_dataset import dataset_configuration, image_labels

    names, rdd_splits = dataset_configuration(rdd_yaml)
    if list(names) != RDD_CLASSES:
        raise ValueError("Expected the four original RDD2022 classes in their published order")
    if output.exists():
        raise FileExistsError(output)

    with ZipFile(flood_zip) as archive, TemporaryDirectory(dir=output.parent) as temp:
        samples = select_floodnet(archive)
        staging = Path(temp) / "dataset"
        used_hashes = set()
        report = {}
        for split, images_dir in rdd_splits.items():
            images_out = staging / "images" / split
            labels_out = staging / "labels" / split
            images_out.mkdir(parents=True)
            labels_out.mkdir(parents=True)
            for image_path, label_path in image_labels(images_dir):
                relative_path = image_path.relative_to(images_dir)
                target_image = images_out / relative_path
                target_label = labels_out / relative_path.with_suffix(".txt")
                target_image.parent.mkdir(parents=True, exist_ok=True)
                target_label.parent.mkdir(parents=True, exist_ok=True)
                target_image.hardlink_to(image_path)
                target_label.hardlink_to(label_path)

            items = []
            for image_id, boxes, shape in samples[split]:
                data = archive.read(f"{split}/{split}-org-img/{image_id}.jpg")
                with Image.open(BytesIO(data)) as image:
                    if (image.height, image.width) != shape:
                        raise ValueError(f"FloodNet image/mask dimensions differ: {image_id}")
                digest = hashlib.sha256(data).hexdigest()
                if digest in used_hashes:
                    raise ValueError(f"FloodNet image content repeats: {image_id}")
                used_hashes.add(digest)
                filename = f"FloodNet_{image_id}"
                (images_out / f"{filename}.jpg").write_bytes(data)
                (labels_out / f"{filename}.txt").write_text(
                    "".join(f"{WATER_INDEX} " + " ".join(f"{v:.7f}" for v in box) + "\n" for box in boxes),
                    encoding="utf-8",
                )
                items.append({"id": image_id, "boxes": len(boxes), "size": list(reversed(shape))})
            report[split] = items

        data_yaml = {
            "path": output.as_posix(), "train": "images/train", "val": "images/val", "test": "images/test",
            "names": RDD_CLASSES + ["water"],
        }
        (staging / "data.yaml").write_text(json.dumps(data_yaml, indent=2), encoding="utf-8")
        (staging / "floodnet_subset.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        staging.replace(output)
    return {
        split: {"positive": sum(item["boxes"] > 0 for item in items), "negative": sum(not item["boxes"] for item in items)}
        for split, items in report.items()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rdd_yaml", type=Path)
    parser.add_argument("floodnet_zip", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(merge(args.rdd_yaml.resolve(), args.floodnet_zip.resolve(), args.output.resolve()), indent=2))


if __name__ == "__main__":
    main()
