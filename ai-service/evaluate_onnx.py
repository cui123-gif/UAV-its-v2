"""Evaluate served YOLO ONNX outputs against YOLO box annotations."""
import argparse
import json
from pathlib import Path

import cv2
import onnxruntime as ort

from inference import class_confidence_thresholds, decode_yolo_output, letterbox, model_classes, model_input_size
from training_dataset import dataset_configuration, image_labels, read_boxes

SRS_PRIORITY_CLASSES = {"rock", "fallen_tree", "water"}
CONFIDENCE_GRID = [round(index / 40, 3) for index in range(3, 23)]


def iou(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    overlap = max(0, min(ax + aw, bx + bw) - max(ax, bx)) * max(0, min(ay + ah, by + bh) - max(ay, by))
    return overlap / (aw * ah + bw * bh - overlap) if overlap else 0.0


def scores(counts):
    tp, fp, fn = (counts[key] for key in ("tp", "fp", "fn"))
    return {
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None,
        "false_alarm_rate": fp / (tp + fp) if tp + fp else None,
        "support": tp + fn,
    }


def fbeta(counts, beta):
    if not 0 < beta < float("inf"):
        raise ValueError("beta must be finite and positive")
    tp, fp, fn = (counts[key] for key in ("tp", "fp", "fn"))
    numerator = (1 + beta ** 2) * tp
    denominator = numerator + beta ** 2 * fn + fp
    return numerator / denominator if denominator else 0.0


def acceptance(name, metrics):
    if not metrics["support"]:
        return "untested"
    precision = metrics["precision"]
    if name in SRS_PRIORITY_CLASSES:
        return "pass" if metrics["recall"] >= 0.90 and precision is not None and precision >= 0.85 else "fail"
    return "pass" if metrics["recall"] >= 0.80 else "fail"


def evaluate(model_path: Path, data_root: Path, size: int | None, conf: float = 0.25,
             split: str = "test", thresholds: dict | None = None, calibrate: bool = False, beta: float = 1.0):
    if calibrate and split != "valid":
        raise ValueError("置信度阈值只能用验证集标定")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 8
    session = ort.InferenceSession(str(model_path), sess_options=options,
                                   providers=["CPUExecutionProvider"])
    model_input = session.get_inputs()[0]
    metadata = session.get_modelmeta().custom_metadata_map
    classes = model_classes(metadata)
    thresholds = class_confidence_thresholds(thresholds or {}, classes)
    size = model_input_size(model_input.shape, metadata, size)
    counts = {cls: {"tp": 0, "fp": 0, "fn": 0} for cls in classes}
    grid = {cls: {limit: [0, 0] for limit in CONFIDENCE_GRID} for cls in classes} if calibrate else {}
    yaml_path = data_root / "data.yaml" if data_root.is_dir() else data_root
    dataset_names, paths = dataset_configuration(yaml_path.resolve())
    if classes != dataset_names:
        raise ValueError("评测集类别索引与模型不一致")
    images = image_labels(paths["val" if split == "valid" else split])
    for image_path, label_path in images:
        frame = cv2.imread(str(image_path))
        if frame is None:
            raise ValueError(f"Cannot read {image_path}")
        tensor, meta = letterbox(frame, size)
        output = session.run(None, {model_input.name: tensor})[0]
        detected = decode_yolo_output(output, meta, classes, conf=CONFIDENCE_GRID[0] if calibrate else conf,
                                      thresholds=thresholds)
        truths = [(classes[index], box) for index, box in read_boxes(label_path, len(classes))]
        matched = set()
        for truth_class, _ in truths:
            counts[truth_class]["fn"] += 1
        for prediction in detected:
            cls = prediction["cls"]
            candidates = [(index, iou(prediction["bbox"], box))
                          for index, (truth_cls, box) in enumerate(truths)
                          if truth_cls == cls and index not in matched]
            best = max(candidates, key=lambda pair: pair[1], default=(None, 0))
            match = best[1] >= 0.5
            if match:
                matched.add(best[0])
            if calibrate:
                for limit, matches in grid[cls].items():
                    if prediction["conf"] >= limit:
                        matches[0 if match else 1] += 1
            if match:
                counts[cls]["tp"] += 1
                counts[cls]["fn"] -= 1
            else:
                counts[cls]["fp"] += 1
    if calibrate:
        for cls, candidates in grid.items():
            support = counts[cls]["tp"] + counts[cls]["fn"]
            if support == 0:
                continue
            results = {limit: {"tp": tp, "fp": fp, "fn": support - tp}
                       for limit, (tp, fp) in candidates.items()}
            metrics = {limit: scores(result) for limit, result in results.items()}
            limit = max(metrics, key=lambda cutoff: (
                cls in SRS_PRIORITY_CLASSES and acceptance(cls, metrics[cutoff]) == "pass",
                fbeta(results[cutoff], beta),
                -abs(cutoff - conf),
            ))
            thresholds[cls] = limit
            counts[cls] = results[limit]
    total = {key: sum(count[key] for count in counts.values()) for key in ("tp", "fp", "fn")}
    per_class = {cls: scores(count) for cls, count in counts.items()}
    if split == "test":
        for cls, metrics in per_class.items():
            metrics["srs_acceptance"] = acceptance(cls, metrics)
    return {"calibration_beta": beta if calibrate else None, "model": str(model_path), "images": len(images), "split": split, "input_size": size,
            "conf": conf, "match_iou": 0.5, **scores(total), "counts": counts,
            "class_conf_thresholds": thresholds, "per_class": per_class}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    parser.add_argument("--data", type=Path, default=Path(__file__).resolve().parents[1] /
                        "training_data" / "rdd2022_china_drone")
    parser.add_argument("--size", type=int)
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--split", choices=["valid", "test"], default="test")
    parser.add_argument("--output", type=Path)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--calibrate", action="store_true")
    options.add_argument("--thresholds", type=Path, help="Use class thresholds from a validation report.")
    parser.add_argument("--beta", type=float, default=1.0, help="F-beta for validation calibration")
    args = parser.parse_args()
    thresholds = json.loads(args.thresholds.read_text(encoding="utf-8"))["class_conf_thresholds"] if args.thresholds else None
    result = json.dumps(evaluate(args.model, args.data, args.size, args.conf, args.split,
                                 thresholds, args.calibrate, args.beta), indent=2)
    if args.output:
        args.output.write_text(result + "\n", encoding="utf-8")
    print(result)
