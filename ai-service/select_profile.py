"""Select class thresholds from validation data and evaluate fixed profiles."""
import argparse
import json
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from compare_models import CACHE, DATA, NAMES, ROOT
from training_dataset import read_boxes
from evaluate_onnx import iou, scores
from box_vote import vote


@lru_cache(None)
def labels(split):
    return {p.stem: list(read_boxes(p, len(NAMES))) for p in (DATA/"labels"/split).glob("*.txt")}


@lru_cache(None)
def predictions(key, split):
    cached = json.loads((CACHE/f"{key}-{split}.json").read_text())
    assert cached["images"].keys() == labels(split).keys()
    return cached


def detections(keys, split):
    first = predictions(keys[0], split)["images"]
    if len(keys) == 1:
        return first
    second = predictions(keys[1], split)["images"]
    return {k: vote(v, second[k]) for k, v in first.items()}


def ranked(keys, split):
    support = [0] * len(NAMES)
    ranked_rows = [[] for _ in NAMES]
    for name, rows in detections(keys, split).items():
        truth = labels(split)[name].copy()
        for label, _ in truth:
            support[label] += 1
        for label, score, box in sorted(rows, key=lambda row: -row[1]):
            matches = ((iou(box, gt), j) for j, (cls, gt) in enumerate(truth) if cls == label)
            quality, idx = max(matches, default=(0, None), key=lambda pair: pair[0])
            if quality >= .5:
                truth.pop(idx)
            ranked_rows[label].append((score, quality >= .5))
    return [(n, sorted(items, reverse=True)) for n, items in zip(support, ranked_rows)]


def measure(data, threshold):
    n, rows = data
    tp = fp = 0
    for score, hit in rows:
        if score < threshold:
            break
        tp += hit
        fp += not hit
    return dict(tp=tp, fp=fp, fn=n-tp)


def best(data):
    # Smooth adjacent thresholds to reduce overfitting on sparse classes.
    grid = {i: scores(measure(data, i/40)) for i in range(2, 32)}
    def utility(i):
        return (sum(grid[j]["f1"] for j in (i-1,i,i+1)), grid[i]["f1"], -abs(12-i))
    i = max(range(3,31), key=utility)
    return i/40, grid[i]


def evaluate(profile, split):
    selected = {tuple(item["models"]) for item in profile.values()}
    results = {keys: ranked(keys, split) for keys in selected}
    counts = {name: measure(results[tuple(profile[name]["models"])][j], profile[name]["threshold"])
              for j, name in enumerate(NAMES)}
    return {"split": split, "images": len(labels(split)), "counts": counts,
            "per_class": {name: scores(row) for name,row in counts.items()},
            **scores({k: sum(row[k] for row in counts.values()) for k in ("tp","fp","fn")})}


def compare(keys, pairs=False):
    groups = [(key,) for key in keys]
    if pairs:
        groups.extend(combinations(keys, 2))
    for group in groups:
        tuned = [best(row) for row in ranked(group, "valid")]
        print("+".join(group), " ".join(f'{m["f1"]:.3f}@{t:.3f}' for t,m in tuned), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("keys", nargs="*")
    parser.add_argument("--pairs", action="store_true")
    parser.add_argument("--evaluate", type=Path)
    parser.add_argument("--split", choices=["valid","test"], default="valid")
    args = parser.parse_args()
    if args.evaluate:
        print(json.dumps(evaluate(json.loads(args.evaluate.read_text()), args.split), indent=2))
    else:
        compare(args.keys, args.pairs)
