"""Score actual batch service responses on every annotated frame, without database writes."""
import asyncio
from collections import Counter
from io import BytesIO
import json
from pathlib import Path
import time

from fastapi import UploadFile
import app
from compare_models import DATA, NAMES
from evaluate_onnx import iou, scores
from training_dataset import read_boxes


async def evaluate(split="test"):
    health = app.health()
    if not health["model_loaded"] or health["extra_model_errors"]:
        raise RuntimeError(health["load_error"] or health["extra_model_errors"])
    files = sorted((DATA/"images"/split).glob("*"))
    counts = {name: Counter(tp=0, fp=0, fn=0) for name in NAMES}
    start = time.perf_counter()
    for index in range(0, len(files), 4):
        paths = files[index:index+4]
        uploads = [UploadFile(file=BytesIO(p.read_bytes()), filename=p.name) for p in paths]
        result = await app.detect_batch(uploads, conf=None, iou=0.45)
        assert len(result["results"]) == len(paths)
        for p, rows in zip(paths, result["results"]):
            truth = list(read_boxes(DATA/"labels"/split/(p.stem+".txt"), len(NAMES)))
            for row in rows:
                cls = row["cls"]
                matches = [(iou(row["bbox"], box), i) for i, (label, box) in enumerate(truth)
                           if NAMES[label] == cls]
                quality, hit = max(matches, key=lambda pair: pair[0], default=(0, None))
                if quality >= 0.5:
                    truth.pop(hit)
                    counts[cls]["tp"] += 1
                else:
                    counts[cls]["fp"] += 1
            for label, _ in truth:
                counts[NAMES[label]]["fn"] += 1
    return {"split": split, "images": len(files), "elapsed_seconds": time.perf_counter()-start,
            "ensemble": health["model"].get("ensemble"), "model": health["model"]["sha256"],
            "thresholds": health["class_conf_thresholds"], "counts": counts,
            "per_class": {name: scores(c) for name, c in counts.items()},
            **scores(sum(counts.values(), Counter()))}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["valid","test"], default="test")
    print(json.dumps(asyncio.run(evaluate(parser.parse_args().split)), indent=2))
