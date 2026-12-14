import numpy as np
import pytest

from inference import (
    CLASSES,
    UnsupportedOutputLayout,
    decode_yolo_output,
    is_vegetation,
    letterbox,
    plan_tiles,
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
    assert results[0]["xyxy"] == pytest.approx((256, 128, 384, 192))
    assert results[1]["cls"] == "alligator_crack"


def test_unknown_layout_fails_instead_of_reporting_clean_road():
    _, meta = letterbox(np.zeros((640, 640, 3), dtype=np.uint8))
    with pytest.raises(UnsupportedOutputLayout):
        decode_yolo_output(np.zeros((1, 84, 8400), dtype=np.float32), meta)


def test_plan_tiles_zooms_large_aerial_frame_and_keeps_small_frame_whole():
    tiles = plan_tiles(1280, 720, 672, 0.2)
    assert len(tiles) == 4
    assert tiles[0] == (0, 0, 672, 672)
    assert all(x1 - x0 == 672 and y1 - y0 == 672 for x0, y0, x1, y1 in tiles)
    assert plan_tiles(600, 600, 672) == [(0, 0, 600, 600)]


def test_per_class_threshold_can_drop_low_confidence_class():
    _, meta = letterbox(np.zeros((640, 640, 3), dtype=np.uint8))
    output = np.zeros((1, 8, 1), dtype=np.float32)
    output[0, :4, 0] = [320, 320, 64, 64]
    output[0, 4, 0] = 0.4  # longitudinal_crack
    assert len(decode_yolo_output(output, meta, CLASSES, conf=0.3)) == 1
    assert decode_yolo_output(output, meta, CLASSES, conf=0.3,
                              conf_map={"longitudinal_crack": 0.5}) == []


def test_vegetation_filter_drops_grass_box_and_keeps_asphalt_box():
    # BGR：纯绿草地 vs 灰色沥青
    grass = np.zeros((100, 100, 3), dtype=np.uint8)
    grass[:, :] = (40, 160, 40)
    asphalt = np.zeros((100, 100, 3), dtype=np.uint8)
    asphalt[:, :] = (120, 120, 120)
    assert is_vegetation(grass, (10, 10, 90, 90)) is True
    assert is_vegetation(asphalt, (10, 10, 90, 90)) is False
