"""Road-water mask inference. RGB input and probability map geometry match train_water."""
import os
import cv2
import numpy as np


def components(prob, cut, area, label=4):
    h, w = prob.shape
    count, labels, stats, _ = cv2.connectedComponentsWithStats((prob >= cut).astype('uint8'))
    sums = np.bincount(labels.ravel(), weights=prob.ravel(), minlength=count)
    rows = []
    for i in range(1, count):
        x, y, a, b, n = map(int, stats[i])
        if n < area or min(a, b) < 2:
            continue
        score = float(sums[i] / (255*n))
        rows.append([label, score, [x/w, y/h, a/w, b/h]])
    return rows


class RoadWater:
    def __init__(self, data, spec, names):
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
        opts.intra_op_num_threads = int(os.environ.get("ORT_THREADS", "4"))
        self.session = ort.InferenceSession(data, sess_options=opts, providers=["CPUExecutionProvider"])
        if (self.session.get_inputs()[0].shape != [1, 3, 336, 448]
                or self.session.get_outputs()[0].shape != [1, 1, 96, 128]):
            raise ValueError("Road-water model dimensions do not match training")
        self.label = names.index("water")
        self.cut = spec["pixel_threshold"]
        self.area = spec["min_pixels"]
        self.gates = spec["gates"]

    def predict(self, frame, views):
        if not any(label == self.label for k in self.gates for label, _, _ in views[k]):
            return []
        image = cv2.resize(frame, (448, 336), interpolation=cv2.INTER_AREA)
        rgb = image[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32)
        prob = self.session.run(None, {"rgb": rgb})[0][0, 0]
        return components((prob*255).astype(np.uint8), self.cut, self.area, self.label)
