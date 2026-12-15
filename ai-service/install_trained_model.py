"""Validate and atomically activate an exported drone ONNX model locally."""
import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

import onnxruntime as ort

from inference import class_confidence_thresholds, model_classes, model_input_size, probe_model

ROOT = Path(__file__).resolve().parents[1]
ACTIVE = ROOT / "weights" / "uav_its.onnx"
BACKUP = ROOT / "weights" / "uav_its_original.onnx"


DEFAULT_SOURCE = "https://huggingface.co/datasets/dronefreak/RDD2022 (China Drone); local YOLO11n fine-tune"
DEFAULT_LICENSE = "Training data CC BY-SA 4.0; YOLO11n pretrained model AGPL-3.0"


def install(source: Path, input_size: int | None, *, output: Path = ACTIVE,
            source_label: str = DEFAULT_SOURCE, license_label: str = DEFAULT_LICENSE,
            confidence: float = 0.25, thresholds: dict | None = None):
    if not 0 <= confidence <= 1:
        raise ValueError("置信度阈值必须位于 0 到 1")
    session = ort.InferenceSession(str(source), providers=["CPUExecutionProvider"])
    embedded = session.get_modelmeta().custom_metadata_map
    names = model_classes(embedded)
    size = model_input_size(session.get_inputs()[0].shape, embedded, input_size)
    probe_model(session, names, size)
    if output.resolve() == ACTIVE.resolve() and ACTIVE.is_file() and not BACKUP.exists():
        shutil.copy2(ACTIVE, BACKUP)
    metadata = {
        "source": source_label,
        "license": license_label,
        "input_size": size,
        "conf_threshold": confidence,
        "class_conf_thresholds": class_confidence_thresholds(thresholds or {}, names),
        "classes": names,
        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    metadata_path = output.with_suffix(".metadata.json")
    temporary = output.with_suffix(".onnx.new")
    temporary_meta = metadata_path.with_suffix(".json.new")
    try:
        shutil.copy2(source, temporary)
        temporary_meta.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, output)
        os.replace(temporary_meta, metadata_path)
    finally:
        temporary.unlink(missing_ok=True)
        temporary_meta.unlink(missing_ok=True)
    return metadata


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--input-size", type=int)
    parser.add_argument("--output", type=Path, default=ACTIVE)
    parser.add_argument("--source-label", default=DEFAULT_SOURCE)
    parser.add_argument("--license-label", default=DEFAULT_LICENSE)
    parser.add_argument("--confidence", type=float, default=0.25)
    parser.add_argument("--thresholds", type=Path, help="Use class thresholds from a validation report.")
    args = parser.parse_args()
    thresholds = json.loads(args.thresholds.read_text(encoding="utf-8"))["class_conf_thresholds"] if args.thresholds else None
    result = install(args.source, args.input_size, output=args.output, source_label=args.source_label,
                     license_label=args.license_label, confidence=args.confidence, thresholds=thresholds)
    print(json.dumps(result, ensure_ascii=False, indent=2))
