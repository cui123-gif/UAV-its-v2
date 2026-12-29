"""Merge prepared YOLO detection datasets, keeping source splits and class labels."""
import argparse
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from training_dataset import audit_dataset, dataset_configuration, image_labels


def merge(output: Path, sources: list[Path]):
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    configs = [dataset_configuration(path.resolve()) for path in sources]
    classes = list(dict.fromkeys(name for names, _ in configs for name in names))
    image_splits: dict[bytes, str] = {}
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".merge-") as folder:
        stage = Path(folder) / "dataset"
        for split, directory in (("train", "train"), ("val", "valid"), ("test", "test")):
            images_dir = stage / "images" / directory
            labels_dir = stage / "labels" / directory
            images_dir.mkdir(parents=True)
            labels_dir.mkdir(parents=True)
            for source_index, (names, splits) in enumerate(configs):
                indices = [classes.index(name) for name in names]
                for index, (image, labels) in enumerate(image_labels(splits[split])):
                    digest = hashlib.sha256(image.read_bytes()).digest()
                    previous = image_splits.setdefault(digest, split)
                    if previous != split:
                        raise ValueError(f"Identical image in {previous} and {split}: {image}")
                    target_name = f"{source_index:02d}_{index:06d}_{image.stem}"
                    target = images_dir / f"{target_name}{image.suffix.lower()}"
                    try:
                        os.link(image, target)
                    except OSError:
                        shutil.copy2(image, target)
                    remapped = []
                    for line in labels.read_text(encoding="utf-8").splitlines():
                        if line.strip():
                            label, *box = line.split()
                            label_index = int(label)
                            if not 0 <= label_index < len(indices):
                                raise ValueError(f"{labels}: invalid class index {label_index}")
                            remapped.append(" ".join([str(indices[label_index]), *box]))
                    (labels_dir / f"{target_name}.txt").write_text(
                        "".join(f"{line}\n" for line in remapped), encoding="utf-8")
        yaml_path = stage / "data.yaml"
        yaml_path.write_text(
            f"train: images/train\nval: images/valid\ntest: images/test\nnames: {json.dumps(classes)}\n",
            encoding="utf-8",
        )
        _, support = audit_dataset(yaml_path)
        (stage / "support.json").write_text(json.dumps(support, indent=2) + "\n", encoding="utf-8")
        stage.rename(output)
    return support


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("sources", nargs="+", type=Path, help="Source data.yaml paths.")
    args = parser.parse_args()
    print(json.dumps(merge(args.output.resolve(), args.sources), indent=2))
