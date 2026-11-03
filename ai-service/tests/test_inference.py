import numpy as np
import pytest

from inference import CLASSES, UnsupportedOutputLayout, decode_yolo_output, letterbox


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
