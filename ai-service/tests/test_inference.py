import numpy as np
import pytest

from inference import (
    CLASSES, DESIGN_CLASSES, UnsupportedOutputLayout, decode_yolo_output, letterbox,
    model_classes,
)


def test_letterbox_preserves_wide_frame_and_rgb_order():
    frame = np.zeros((320, 640, 3), dtype=np.uint8)
    frame[:, :, 0] = 255
    tensor, meta = letterbox(frame)
    assert tensor.shape == (1, 3, 640, 640)
    assert tensor.dtype == np.float32
    assert (meta.scale, meta.pad_x, meta.pad_y) == (1.0, 0, 160)
    assert tensor[0, 2, 320, 320] == 1.0


def test_yolo11_channel_first_boxes_map_back_and_nms_per_class():
    _, meta = letterbox(np.zeros((320, 640, 3), dtype=np.uint8))
    output = np.zeros((1, 8, 3), dtype=np.float32)
    output[0, :4, :] = np.array([[320, 320, 320], [320, 320, 320], [128, 128, 128], [64, 64, 64]])
    output[0, 7, :2] = [0.9, 0.8]
    output[0, 6, 2] = 0.85
    results = decode_yolo_output(output, meta, CLASSES)
    assert len(results) == 2
    assert results[0]["cls"] == "pothole"
    assert results[0]["bbox"] == [0.4, 0.4, 0.2, 0.2]
    assert results[1]["cls"] == "alligator_crack"


def test_unknown_layout_fails_instead_of_reporting_clean_road():
    _, meta = letterbox(np.zeros((640, 640, 3), dtype=np.uint8))
    with pytest.raises(UnsupportedOutputLayout):
        decode_yolo_output(np.zeros((1, 84, 8400), dtype=np.float32), meta)


def test_design_export_keeps_class_order_and_structural_category():
    names = sorted(DESIGN_CLASSES)
    order = {index: names[index] for index in range(len(names) - 1, -1, -1)}
    metadata = {"names": repr(order)}
    assert model_classes(metadata) == names
    with pytest.raises(ValueError, match="顺序不一致"):
        model_classes(metadata, list(reversed(names)))

    _, meta = letterbox(np.zeros((640, 640, 3), dtype=np.uint8))
    output = np.zeros((1, 4 + len(names), 1), dtype=np.float32)
    output[0, :4, 0] = [300, 300, 10, 15]
    output[0, 4 + names.index("tunnel_lining_crack"), 0] = 0.95
    detections = decode_yolo_output(output, meta, names)
    assert (detections[0]["cls"], detections[0]["category"]) == ("tunnel_lining_crack", "C")


def test_class_threshold_recovers_lower_scored_target():
    _, meta = letterbox(np.zeros((640, 640, 3), dtype=np.uint8))
    output = np.zeros((1, 8, 1), dtype=np.float32)
    output[0, :4, 0] = [300, 300, 10, 15]
    output[0, 6, 0] = 0.2

    assert decode_yolo_output(output, meta, conf=0.25) == []
    detections = decode_yolo_output(output, meta, conf=0.25, thresholds={"alligator_crack": 0.15})
    assert [row["cls"] for row in detections] == ["alligator_crack"]
