"""Cache low-confidence boxes for reproducible validation and class-wise selection."""
from pathlib import Path
import argparse, hashlib, json
from ensemble import low_light, NIGHT_LUT, restore_box
import cv2
import numpy as np
import onnxruntime as ort
from inference import decode_yolo_output, letterbox, model_classes

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "training_data/road_inspection_multi_ice"
NAMES = json.loads((ROOT/"weights/inspection_7cls.metadata.json").read_text())["classes"]
CACHE = ROOT / "tmp/boxes"
MODELS = {
    "road11": ROOT/"training_data/external/road11.onnx",
    "road26": ROOT/"training_data/external/road26.onnx",
    "base": ROOT/"weights/inspection_7cls.onnx",
    "github": ROOT/"training_data/candidates/github_legacy/legacy.onnx",
    "six": ROOT/"weights/uav_its_yolo11n_6.onnx",
    "rdd": ROOT/"training_data/runs/china_drone_yolo11n_balanced/weights/best.onnx",
}


def cache(key, split):
    name, size = key.rsplit("_", 1)
    size = int(size)
    night = name.endswith("-night")
    name = name.removesuffix("-night")
    flip = name.endswith("-flip")
    name = name.removesuffix("-flip")
    path = MODELS.get(name, ROOT/"training_data/runs"/name/"weights/best.onnx")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if name == "github" and digest != "a93a8e1735aaf6cd502d13be54684b6335eb8cca1eec270d053e43550531e1f9":
        raise ValueError("Unexpected GitHub model")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    session = ort.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])
    meta = session.get_modelmeta().custom_metadata_map
    if name in ("road11","road26"):
        from ast import literal_eval
        classes = [literal_eval(meta["names"])[i] for i in range(4)]
    else:
        classes = model_classes(meta)
    images = {}
    for p in sorted((DATA/"images"/split).glob("*")):
        frame = cv2.imread(str(p))
        if night:
            if not low_light(frame, 70):
                images[p.stem] = []
                continue
            frame = cv2.LUT(frame,NIGHT_LUT)
        tensor, meta = letterbox(cv2.flip(frame, 1) if flip else frame, size)
        raw = session.run(None, {session.get_inputs()[0].name: tensor})[0]
        if name in ("road11","road26"):
            raw = raw[0]
            if classes != ["D00","D10","D20","D40"] or raw.shape[1] != 6:
                raise ValueError("Unexpected RDD output")
            det = raw[raw[:,4] >= .025]
            raw = np.zeros((len(det),8),np.float32)
            raw[:,:2] = (det[:,:2]+det[:,2:4])/2
            raw[:,2:4] = det[:,2:4]-det[:,:2]
            raw[np.arange(len(det)),4+det[:,5].astype(int)] = det[:,4]
        rows = decode_yolo_output(raw, meta, NAMES[:4] if name in ("road11","road26") else classes, conf=0.025)
        if flip:
            for row in rows:
                row["bbox"] = restore_box(row["bbox"], True)
        images[p.stem] = [[NAMES.index(row["cls"]), row["conf"], row["bbox"]] for row in rows]
    CACHE.mkdir(exist_ok=True)
    (CACHE/f"{key}-{split}.json").write_text(json.dumps(dict(sha256=digest, images=images)))
    print("cached", key, split, len(images), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("keys", nargs="+")
    parser.add_argument("--split", choices=["train","valid","test"], default="valid")
    args = parser.parse_args()
    for key in args.keys:
        try:
            cache(key, args.split)
        except Exception as exc:
            print(key, exc, flush=True)
            if len(args.keys) == 1:
                raise

