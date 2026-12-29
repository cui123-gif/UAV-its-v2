"""Fine-tune with repeated minority images. Never train on validation/test images."""
import argparse
import hashlib
from pathlib import Path
import yaml
import torch
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "training_data/road_inspection_multi_ice"
RUNS = ROOT / "training_data/runs"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="minority_v4")
    parser.add_argument("--epochs", type=int, default=4)
    parser.add_argument("--context", action="store_true", help="Small input, stronger view augmentation")
    args = parser.parse_args()
    run = RUNS / args.name
    run.mkdir(exist_ok=False)
    seen = set()
    train = []
    for split in ["test", "valid", "train"]:
        current = set()
        for p in sorted((DATA / "images" / split).glob("*")):
            digest = hashlib.sha256(p.read_bytes()).digest()
            if digest in seen:
                raise ValueError(f"Cross-split duplicate {p.name}")
            current.add(digest)
            if split != "train":
                continue
            labels = DATA / "labels" / split / (p.stem + ".txt")
            classes = {int(line.split()[0]) for line in labels.read_text().splitlines() if line}
            # Keep all rare targets and a stable background/common-class replay set.
            if not classes.intersection({2, 4, 6}) and int.from_bytes(digest[:4], "big") % 3:
                continue
            repeats = 2 if 6 in classes or 2 in classes else 1
            train.extend([str(p)] * repeats)
        seen.update(current)
    print("training samples", len(train), flush=True)
    (run / "train.txt").write_text("\n".join(train))
    config = yaml.safe_load((DATA / "data.yaml").read_text())
    config.update(path=str(DATA), train=str(run / "train.txt"))
    (run / "data.yaml").write_text(yaml.safe_dump(config))
    torch.backends.cudnn.enabled = False
    parent = "minority_v4" if args.context else "road_inspection_yolo11n_7"
    model = YOLO(str(RUNS / parent / "weights/best.pt"))
    size = 352 if args.context else 512
    augment = dict(flipud=0.5, degrees=8, scale=0.4, hsv_v=0.42, translate=0.12) if args.context else dict(
        scale=0.25, hsv_v=0.25, translate=0.07)
    model.train(data=str(run / "data.yaml"), epochs=args.epochs, imgsz=size, batch=4,
                device=0, workers=0, seed=42, deterministic=True, amp=False, freeze=5 if args.context else 10,
                project=str(RUNS), name=args.name, exist_ok=True, optimizer="AdamW",
                lr0=0.00024 if args.context else 0.00045, lrf=0.15, warmup_epochs=0, cos_lr=True, hsv_s=0.35,
                **augment, mosaic=0, plots=False,
                verbose=False, save_period=2)
    YOLO(str(run / "weights/best.pt")).export(format="onnx", imgsz=size, simplify=False, dynamic=True)


if __name__ == "__main__":
    main()
