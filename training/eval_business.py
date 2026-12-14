"""业务口径评估：分类别 AP、小/中/大目标 AP、以及“每帧误检 ≤ N 时的召回”。

用法：
    python eval_business.py --weights <best.pt> --data dataset_da.yaml \
        --out eval_business.json [--split val] [--max-fp 0.2]

与 mAP 的区别：实际巡检关心的是“允许每帧少量误检的前提下，能召回多少真病害”，
以及细裂缝（小目标）到底检得怎么样。
"""
import argparse
import glob
import json
import os
from pathlib import Path

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

import numpy as np
import torch
from ultralytics import YOLO

COCO_THRESHOLDS = np.arange(0.5, 1.0, 0.05)


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--weights", required=True)
    p.add_argument("--data", default="dataset_da.yaml")
    p.add_argument("--split", default="val")
    p.add_argument("--imgsz", type=int, default=896)
    p.add_argument("--batch", type=int, default=8)
    p.add_argument("--conf", type=float, default=0.05, help="统计曲线时的最低阈值")
    p.add_argument("--max-fp", type=float, default=0.2, help="允许的每帧误检上限")
    p.add_argument("--device", default=None)
    p.add_argument("--out", default="eval_business.json")
    return p.parse_args()


def load_split(data_yaml: Path, split: str) -> list[str]:
    import yaml
    cfg = yaml.safe_load(data_yaml.read_text(encoding="utf-8"))
    root = Path(cfg.get("path", data_yaml.parent))
    entry = cfg[split]
    if isinstance(entry, str):
        target = Path(entry)
        if not target.is_absolute():
            target = root / target
        if target.suffix in (".txt", ".csv"):
            lines = [line.strip() for line in target.read_text(encoding="utf-8").splitlines()]
            files = []
            for line in lines:
                if not line:
                    continue
                path = Path(line)
                files.append(str(path if path.is_absolute() else root / path))
            return files
        return sorted(glob.glob(str(target / "*.jpg")) + glob.glob(str(target / "*.png")))
    return sorted(glob.glob(os.path.join(root, str(entry), "*.jpg")))


def label_dir_for(image_path: str) -> Path:
    parts = Path(image_path).parts
    idx = parts.index("images")
    return Path(*parts[:idx], "labels", *parts[idx + 1:]).with_suffix(".txt")


def load_gt(image_path: str, width: int, height: int) -> list[tuple]:
    path = label_dir_for(image_path)
    boxes = []
    if not path.exists():
        return boxes
    for line in path.read_text(encoding="utf-8").splitlines():
        a = line.split()
        if len(a) < 5:
            continue
        cls = int(float(a[0]))
        cx, cy, bw, bh = (float(v) for v in a[1:5])
        x1, y1 = (cx - bw / 2) * width, (cy - bh / 2) * height
        x2, y2 = (cx + bw / 2) * width, (cy + bh / 2) * height
        boxes.append((cls, x1, y1, x2, y2))
    return boxes


def iou_matrix(pred: np.ndarray, gt: np.ndarray) -> np.ndarray:
    if len(pred) == 0 or len(gt) == 0:
        return np.zeros((len(pred), len(gt)), dtype=np.float32)
    px1, py1, px2, py2 = pred.T
    gx1, gy1, gx2, gy2 = gt.T
    ix1 = np.maximum(px1[:, None], gx1[None, :])
    iy1 = np.maximum(py1[:, None], gy1[None, :])
    ix2 = np.minimum(px2[:, None], gx2[None, :])
    iy2 = np.minimum(py2[:, None], gy2[None, :])
    inter = np.clip(ix2 - ix1, 0, None) * np.clip(iy2 - iy1, 0, None)
    area_p = (px2 - px1) * (py2 - py1)
    area_g = (gx2 - gx1) * (gy2 - gy1)
    return inter / (area_p[:, None] + area_g[None, :] - inter + 1e-9)


def voc_ap(recall: np.ndarray, precision: np.ndarray) -> float:
    mrec = np.concatenate([[0.0], recall, [1.0]])
    mpre = np.concatenate([[1.0], precision, [0.0]])
    for i in range(len(mpre) - 2, -1, -1):
        mpre[i] = max(mpre[i], mpre[i + 1])
    idx = np.where(mrec[1:] != mrec[:-1])[0]
    return float(np.sum((mrec[idx + 1] - mrec[idx]) * mpre[idx + 1]))


def main():
    args = parse_args()
    data_yaml = Path(args.data)
    images = load_split(data_yaml, args.split)
    if not images:
        raise SystemExit("验证集为空，请检查 --data 路径")
    device = args.device or ("0" if torch.cuda.is_available() else "cpu")
    model = YOLO(args.weights)

    names = model.names if isinstance(model.names, dict) else dict(enumerate(model.names))
    nc = len(names)
    # 每类：[(score, tp), ...] 用于 AP；帧级统计用于业务指标
    class_hits: dict[int, list] = {c: [] for c in range(nc)}
    n_gt = {c: 0 for c in range(nc)}
    frames = []          # (pred_scores_all, n_true_matched_at_each_thr) 简化：逐帧存 (pred, gt)
    size_buckets = {"small": [0, 0], "medium": [0, 0], "large": [0, 0]}

    for path in images:
        result = model.predict(path, imgsz=args.imgsz, conf=args.conf, iou=0.45,
                               device=device, verbose=False)[0]
        h, w = result.orig_shape
        gt = load_gt(path, w, h)
        for cls, *_ in gt:
            n_gt[cls] = n_gt.get(cls, 0) + 1

        preds = []
        if result.boxes is not None and len(result.boxes):
            preds = list(zip(result.boxes.cls.cpu().numpy().astype(int).tolist(),
                             result.boxes.conf.cpu().numpy().tolist(),
                             result.boxes.xyxy.cpu().numpy().tolist()))
        frames.append((preds, gt))

        # AP@0.5（VOC 口径）
        for cls in range(nc):
            gt_cls = np.array([g[1:] for g in gt if g[0] == cls], dtype=np.float32)
            pr_cls = [(c, s, b) for c, s, b in preds if c == cls]
            if len(gt_cls) == 0 and not pr_cls:
                continue
            pr_cls.sort(key=lambda x: -x[1])
            matched = np.zeros(len(gt_cls), dtype=bool)
            for _, score, box in pr_cls:
                inter = iou_matrix(np.array([box], dtype=np.float32), gt_cls)[0]
                best = int(np.argmax(inter)) if len(inter) else -1
                tp = bool(len(inter) and inter[best] >= 0.5 and not matched[best])
                if tp:
                    matched[best] = True
                class_hits[cls].append((score, tp))

        # 尺寸分桶召回@0.5（按 GT 框面积占全图比例）
        area_total = float(w * h)
        for cls, x1, y1, x2, y2 in gt:
            ratio = (x2 - x1) * (y2 - y1) / area_total
            key = "small" if ratio < 0.01 else ("medium" if ratio < 0.05 else "large")
            size_buckets[key][1] += 1
            gt_box = np.array([[x1, y1, x2, y2]], dtype=np.float32)
            pr = [b for c, s, b in preds if c == cls]
            if pr and iou_matrix(np.array(pr, dtype=np.float32), gt_box).max() >= 0.5:
                size_buckets[key][0] += 1

    # 分类别 AP@0.5
    ap50 = {}
    for cls, hits in class_hits.items():
        if not hits:
            ap50[names[cls]] = None
            continue
        hits.sort(key=lambda x: -x[0])
        tp = np.array([h[1] for h in hits], dtype=np.float32)
        fp = 1 - tp
        tp_cum, fp_cum = np.cumsum(tp), np.cumsum(fp)
        recall = tp_cum / max(n_gt[cls], 1)
        precision = tp_cum / np.maximum(tp_cum + fp_cum, 1e-9)
        ap50[names[cls]] = round(voc_ap(recall, precision), 4)

    # 业务运行点：每帧误检 ≤ max-fp 时的召回
    total_gt = sum(n_gt.values())
    curve = []
    for thr in np.arange(0.05, 0.61, 0.05):
        tp = fp = 0
        for preds, gt in frames:
            kept = [(c, s, b) for c, s, b in preds if s >= thr]
            matched = {}
            for c, s, b in sorted(kept, key=lambda x: -x[1]):
                gt_cls = np.array([g[1:] for g in gt if g[0] == c], dtype=np.float32)
                if len(gt_cls) == 0:
                    fp += 1
                    continue
                inter = iou_matrix(np.array([b], dtype=np.float32), gt_cls)[0]
                best = int(np.argmax(inter))
                used = matched.setdefault(c, set())
                if inter[best] >= 0.5 and best not in used:
                    used.add(best)
                    tp += 1
                else:
                    fp += 1
        curve.append({"conf": round(float(thr), 2),
                      "recall": round(tp / max(total_gt, 1), 4),
                      "fp_per_frame": round(fp / max(len(frames), 1), 4)})

    feasible = [c for c in curve if c["fp_per_frame"] <= args.max_fp]
    best_point = max(feasible, key=lambda c: c["recall"]) if feasible else None

    payload = {
        "weights": str(args.weights),
        "split": args.split,
        "images": len(images),
        "gt_total": total_gt,
        "ap50": ap50,
        "map50": round(float(np.mean([v for v in ap50.values() if v is not None])), 4)
        if any(v is not None for v in ap50.values()) else None,
        "size_recall": {k: (round(v[0] / v[1], 4) if v[1] else None)
                        for k, v in size_buckets.items()},
        "size_counts": {k: v[1] for k, v in size_buckets.items()},
        "operating_point": best_point,
        "curve": curve,
    }
    Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print("== 业务评估 ==")
    print(f"验证图 {len(images)} 张，真值 {total_gt} 个")
    for name, value in ap50.items():
        print(f"  AP50 {name:<20} {value}")
    print(f"  mAP50 {payload['map50']}")
    print("  尺寸召回：", payload["size_recall"], payload["size_counts"])
    if best_point:
        print(f"  运行点 conf={best_point['conf']} → recall={best_point['recall']}, "
              f"FP/帧={best_point['fp_per_frame']}")
    print(f"结果已写入 {args.out}")


if __name__ == "__main__":
    main()
