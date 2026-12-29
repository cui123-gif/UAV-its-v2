import numpy as np
from fastapi.testclient import TestClient

import app as service
from box_vote import combine, vote


def test_pairs_do_not_duplicate_or_cross_classes():
    rect = [0.2, 0.1, 0.3, 0.4]
    a = [(0, .8, rect), (0, .4, rect), (1, .6, rect)]
    b = [(0, .6, rect)]
    assert vote(a, b) == [(0, .7, rect), (1, .45, rect), (0, .3, rect)]
    assert combine({"a": a, "b": b}, [["b"], ["a"]]) == [(0, .6, rect), (1, .6, rect)]


def test_service_single_and_batch_match_on_real_images():
    from pathlib import Path
    import pytest
    paths = sorted((Path(__file__).resolve().parents[2]/"output/demo-7classes").glob("*.jpg"))
    if not paths or not service.health()["model_loaded"]:
        pytest.skip("Real-image comparison requires local demonstration photos and ONNX weights")
    client = TestClient(service.app)
    files = [(p.name, p.read_bytes(), "image/jpeg") for p in paths]
    response = client.post("/detect-batch", files=[("files", f) for f in files])
    assert response.status_code == 200
    for payload, batch in zip(files, response.json()["results"], strict=True):
        result = client.post("/detect", files={"file": payload}, data={"include_suspect": "false"})
        assert result.status_code == 200
        single = result.json()["detections"]
        assert len(single) == len(batch)
        for a,b in zip(single,batch):
            assert a["cls"] == b["cls"] and a["model_sha256"] == b["model_sha256"]
            assert abs(a["conf"] - b["conf"]) < .001
            np.testing.assert_allclose(a["bbox"], b["bbox"], atol=.001)


def test_mixed_light_batch_keeps_order_and_reuses_sessions(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace
    import ensemble

    calls = []

    class FakeSession:
        def get_inputs(self):
            return [SimpleNamespace(name="x", shape=["n", 3, 32, 32])]

        def run(self, outputs, inputs):
            calls.append(len(inputs["x"]))
            return [inputs["x"]]

    def decode(tensor, *args, **kwargs):
        return [{"label": 0, "conf": float(tensor.mean()), "bbox": [.1, .2, .3, .4]}]

    monkeypatch.setattr(ensemble, "decode_yolo_output", decode)
    spec = {"sha256": "test", "input_size": 32}
    config = {"night_mean_below": 70, "views": {"base": spec, "light": dict(spec, transform="night", reuse="base")},
              "classes": {"road_ice": {"views": ["light"], "day_views": ["base"], "threshold": .3}}}
    path = tmp_path/"profile.json"
    path.write_text(json.dumps(config))
    model = ensemble.Ensemble(path, FakeSession(), "test", ["road_ice"], None)
    batch = [np.full((32, 32, 3), x, np.uint8) for x in (190, 30, 170, 50)]
    results = model.predict(batch, .45, (0, 0), None)
    assert calls == [4, 2]
    assert [r[0]["model_id"] for r in results] == ["base", "light", "base", "light"]
    np.testing.assert_allclose([r[0]["conf"] for r in results],
                               np.array([190, ensemble.NIGHT_LUT[30], 170, ensemble.NIGHT_LUT[50]])/255,
                               atol=.001)
    np.testing.assert_allclose(ensemble.restore_box([.1, .2, .3, .4], True), [.6, .2, .3, .4])


def test_water_mask_separates_components_and_drops_noise():
    from road_water import components
    prob = np.zeros((20, 40), np.uint8)
    prob[1, 0] = 255
    prob[4:10, 12:22] = 204
    prob[13:18, 25:31] = 153
    rows = components(prob, 96, 30)
    assert len(rows) == 2
    assert rows[0] == [4, .8, [.3, .2, .25, .3]]
    assert rows[1] == [4, .6, [.625, .65, .15, .25]]


def test_water_gate_skips_dry_frames():
    from road_water import RoadWater
    segmenter = RoadWater.__new__(RoadWater)
    segmenter.label, segmenter.gates = 4, ["base", "other"]
    assert segmenter.predict(None, {"base": [], "other": [(2, .95, [])]}) == []
