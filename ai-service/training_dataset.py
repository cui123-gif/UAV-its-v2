"""Read local YOLO detect data and audit presence of each required class."""
from pathlib import Path

import yaml

from inference import DESIGN_CLASSES, validate_classes

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}


def dataset_configuration(yaml_path: Path):
    settings = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    root = Path(settings.get("path") or yaml_path.parent)
    if not root.is_absolute():
        root = yaml_path.parent / root
    names = validate_classes(settings["names"])
    splits = {split: root / settings[split] for split in ("train", "val", "test")}
    return names, splits


def image_labels(images_dir: Path):
    parts = list(images_dir.parts)
    if "images" not in parts:
        raise ValueError(f"YOLO image directory must be under an images folder: {images_dir}")
    image_part = len(parts) - 1 - parts[::-1].index("images")
    parts[image_part] = "labels"
    labels_dir = Path(*parts)
    images = sorted(path for path in images_dir.rglob("*") if path.suffix.lower() in IMAGE_EXTENSIONS)
    if not images:
        raise ValueError(f"No images in {images_dir}")
    return [(path, labels_dir / path.relative_to(images_dir).with_suffix(".txt")) for path in images]


def read_boxes(label_path: Path, class_count: int):
    """Require an explicit empty annotation file for a known negative image."""
    for line_no, line in enumerate(label_path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            index, x, y, width, height = line.split()
            index = int(index)
            x, y, width, height = map(float, (x, y, width, height))
            if not (0 <= index < class_count and 0 <= x <= 1 and 0 <= y <= 1
                    and 0 < width <= 1 and 0 < height <= 1):
                raise ValueError
        except ValueError as exc:
            raise ValueError(f"{label_path}:{line_no}: invalid normalized YOLO box") from exc
        yield index, [x - width / 2, y - height / 2, width, height]


def audit_dataset(yaml_path: Path, full_taxonomy: bool = False):
    names, splits = dataset_configuration(yaml_path.resolve())
    required = DESIGN_CLASSES if full_taxonomy else set(names)
    missing = required.difference(names)
    if missing:
        raise ValueError(f"Dataset classes missing from names: {', '.join(sorted(missing))}")
    audit = {}
    for split, images_dir in splits.items():
        samples = image_labels(images_dir)
        counts = dict.fromkeys(names, 0)
        for _, label in samples:
            for index, _ in read_boxes(label, len(names)):
                counts[names[index]] += 1
        missing = [name for name in sorted(required) if not counts[name]]
        if missing:
            raise ValueError(f"Split {split} has no boxes for: {', '.join(missing)}")
        audit[split] = {"images": len(samples), "boxes": counts}
    return names, audit
