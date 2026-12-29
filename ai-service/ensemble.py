"""Pinned, class-specific ONNX inference for both HTTP image and video paths."""
import hashlib
import json
from pathlib import Path

import numpy as np
import cv2

from box_vote import combine
from road_water import RoadWater
from inference import class_confidence_thresholds, decode_yolo_output, letterbox


NIGHT_LUT = np.rint(255 * (np.arange(256)/255)**0.55).astype(np.uint8)


def low_light(frame, limit):
    return cv2.mean(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))[0] < limit


def restore_box(box, mirrored):
    if not mirrored:
        return box
    x, y, w, h = box
    return [max(0, 1-x-w), y, w, h]


class Ensemble:
    def __init__(self, path, primary, digest, names, open_model):
        payload = Path(path).read_bytes()
        config = json.loads(payload)
        self.sha256 = hashlib.sha256(payload).hexdigest()
        self.names = names
        self.sessions = {"base": primary}
        self.views = {}
        self.sources = {}
        self.night_limit = config.get("night_mean_below", 32)
        self.transforms = {}
        self.segmenters = {}
        for key, spec in config["views"].items():
            self.sources[key] = spec["sha256"]
            mode = spec.get("transform")
            self.transforms[key] = mode
            if mode not in (None, "night", "mirror"):
                raise ValueError("Invalid input transform")
            if "reuse" in spec:
                parent = spec["reuse"]
                if (mode not in ("mirror", "night") or parent not in self.views
                        or self.sources[parent] != spec["sha256"] or self.views[parent] != spec["input_size"]):
                    raise ValueError("增强视图与原模型不一致")
                self.sessions[key] = self.sessions[parent]
            elif key == "base":
                if digest != spec["sha256"]:
                    raise ValueError("主模型与融合配置不一致")
            else:
                model = (Path(path).parent / spec["file"]).resolve()
                if model.parent != Path(path).parent.resolve():
                    raise ValueError("模型必须位于权重目录")
                data = model.read_bytes()
                if hashlib.sha256(data).hexdigest() != spec["sha256"]:
                    raise ValueError("辅助模型权重校验失败")
                if spec.get("kind") == "road_water":
                    if not spec["gates"] or not set(spec["gates"]).issubset(self.sessions):
                        raise ValueError("Invalid road-water detector gates")
                    self.segmenters[key] = RoadWater(data, spec, names)
                    self.views[key] = spec["input_size"]
                    continue
                session, classes, size, _ = open_model(data, spec)
                if classes != names or size != spec["input_size"]:
                    raise ValueError("融合模型的类别或输入尺寸不一致")
                self.sessions[key] = session
            self.views[key] = spec["input_size"]
        self.rules = [config["classes"][name]["views"] for name in names]
        if any(len(set(rule)) != len(rule) or len(rule) not in (1, 2)
               or not set(rule).issubset(self.views) for rule in self.rules):
            raise ValueError("融合配置类别路由无效")
        self.day_rules = [config["classes"][name].get("day_views", rule)
                          for name, rule in zip(names, self.rules)]
        if any(len(rule) not in (1, 2) or len(set(rule)) != len(rule)
               or any(k not in self.views or self.transforms[k] == "night" for k in rule)
               for rule in self.day_rules):
            raise ValueError("日间模型配置无效")
        self.scales = [config["classes"][name].get("box_scale", [1, 1]) for name in names]
        if any(len(scale) != 2 or not all(0 < s <= 1 for s in scale) for scale in self.scales):
            raise ValueError("Invalid box calibration")
        self.thresholds = class_confidence_thresholds(
            {name: config["classes"][name]["threshold"] for name in names}, names)

    def predict(self, frames, iou, offset, conf):
        views = [{} for _ in frames]
        check_light = "night" in self.transforms.values()
        dark = [check_light and low_light(frame, self.night_limit) for frame in frames]
        for key, size in self.views.items():
            if key in self.segmenters:
                for frame, dest in zip(frames, views):
                    dest[key] = self.segmenters[key].predict(frame, dest)
                continue
            session = self.sessions[key]
            meta_input = session.get_inputs()[0]
            mode = self.transforms[key]
            indices = [i for i in range(len(frames)) if mode != "night" or dark[i]]
            if not indices:
                continue
            prepared = []
            for i in indices:
                image = frames[i]
                if mode == "mirror":
                    image = cv2.flip(image, 1)
                elif mode == "night":
                    image = cv2.LUT(image, NIGHT_LUT)
                prepared.append(letterbox(image, size))
            if len(indices) > 1 and meta_input.shape[0] != 1:
                batch = np.concatenate([x[0] for x in prepared])
                outputs = session.run(None, {meta_input.name: batch})[0]
            else:
                outputs = [session.run(None, {meta_input.name: x[0]})[0] for x in prepared]
            for index, output, (_, meta) in zip(indices, outputs, prepared):
                decoded = decode_yolo_output(output, meta, self.names,
                                             conf=min(.025, conf/2) if conf else .025, iou=iou)
                views[index][key] = [(d["label"], d["conf"], restore_box(d["bbox"], mode == "mirror"))
                                     for d in decoded]
        result = []
        ox, oy = offset
        for frame, raw, night in zip(frames, views, dark):
            rules = self.rules if night else self.day_rules
            h, w = frame.shape[:2]
            rows = []
            for label, score, (x, y, bw, bh) in combine(raw, rules):
                scale_x, scale_y = self.scales[label]
                x += bw * (1-scale_x) / 2
                y += bh * (1-scale_y) / 2
                bw *= scale_x
                bh *= scale_y
                rule = rules[label]
                source = rule[0] if len(rule) == 1 else "ensemble"
                rows.append({"cls": self.names[label], "label": label, "conf": score,
                             "model_id": source, "model_sha256": self.sources.get(source, self.sha256),
                             "xyxy": (ox + x*w, oy + y*h, ox + min(x+bw, 1)*w, oy + min(y+bh, 1)*h)})
            result.append(rows)
        return result
