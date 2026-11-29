"""Fine-tune a small detector on RDD2022 China Drone and export ONNX.

Run with the isolated GPU training environment after download_drone_dataset.py.
The held-out test split is evaluated only after training.
"""
import argparse
import json
from pathlib import Path

import torch
from ultralytics import YOLO

from training_dataset import audit_dataset

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "training_data" / "rdd2022_china_drone" / "data.yaml"
RUNS = ROOT / "training_data" / "runs"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--imgsz", type=int, default=416)
    parser.add_argument("--model", type=Path, default=ROOT / "weights" / "yolo11n.pt")
    parser.add_argument("--name", default="china_drone_yolo11n")
    parser.add_argument("--lr0", type=float)
    parser.add_argument("--class-weight-power", type=float, default=0.0)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--device", default="0")
    parser.add_argument("--full-taxonomy", action="store_true",
                        help="Require annotations for all design classes in each data split.")
    args = parser.parse_args()
    if not 0 <= args.class_weight_power <= 1:
        parser.error("--class-weight-power must be between 0 and 1")
    data_path = args.data.resolve()
    if not data_path.is_file():
        raise SystemExit(f"Missing dataset: {data_path}")
    try:
        names, support = audit_dataset(data_path, args.full_taxonomy)
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(f"Dataset audit failed: {exc}") from exc
    # This 4 GB laptop GPU has less than 2 GB free while Windows drives the display;
    # cuDNN's convolution workspace search fails before the first training step.
    torch.backends.cudnn.enabled = False
    model = YOLO(str(args.model))
    finetune = {"optimizer": "AdamW", "lr0": args.lr0, "warmup_epochs": 0}
    if args.lr0 is None:
        finetune = {}
    model.train(data=str(data_path), epochs=args.epochs, batch=args.batch, imgsz=args.imgsz,
                device=args.device, workers=0, patience=8, seed=42, deterministic=True,
                project=str(RUNS), name=args.name, exist_ok=True,
                plots=False, verbose=False, amp=False, mosaic=0.0, cls_pw=args.class_weight_power, **finetune)
    best = RUNS / args.name / "weights" / "best.pt"
    trained = YOLO(str(best))
    metrics = trained.val(data=str(data_path), split="test", imgsz=args.imgsz,
                          device=args.device, batch=args.batch, workers=0, plots=False, verbose=False)
    exported = trained.export(format="onnx", imgsz=args.imgsz, simplify=True, dynamic=True)
    summary = {
        "checkpoint": str(best), "onnx": str(exported), "test_map50": float(metrics.box.map50),
        "test_map50_95": float(metrics.box.map), "test_precision": float(metrics.box.mp),
        "test_recall": float(metrics.box.mr),
        "classes": names, "dataset_support": support,
    }
    (RUNS / args.name / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
