import numpy as np
import pytest

from inference import (
    CLASSES,
    DESIGN_CLASSES,
    UnsupportedOutputLayout,
    apply_crack_orientation,
    crack_orientation,
    decode_yolo_output,
    is_vegetation,
    letterbox,
    merge_collinear_cracks,
    model_classes,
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


def test_crack_orientation_reads_dominant_line_direction():
    # 深灰底 + 黑色竖线 = 纵向裂缝
    frame = np.full((200, 200, 3), 150, dtype=np.uint8)
    frame[:, 98:102] = 20
    assert crack_orientation(frame, (20, 20, 180, 180)) == "longitudinal_crack"

    # 同一画面旋转 90 度 = 横向裂缝
    rotated = np.full((200, 200, 3), 150, dtype=np.uint8)
    rotated[98:102, :] = 20
    assert crack_orientation(rotated, (20, 20, 180, 180)) == "transverse_crack"


def test_apply_crack_orientation_relabels_only_cracks():
    frame = np.full((200, 200, 3), 150, dtype=np.uint8)
    frame[98:102, :] = 20
    dets = [
        {"label": 0, "cls": "longitudinal_crack", "conf": 0.4, "xyxy": (20, 20, 180, 180)},
        {"label": 3, "cls": "pothole", "conf": 0.5, "xyxy": (20, 20, 180, 180)},
    ]
    out = apply_crack_orientation(dets, frame, enabled=True)
    assert out[0]["cls"] == "transverse_crack" and out[0]["label"] == 1
    assert out[1]["cls"] == "pothole"


def test_merge_collinear_cracks_joins_split_segments():
    dets = [
        {"label": 0, "cls": "longitudinal_crack", "conf": 0.40, "xyxy": (10, 10, 20, 60)},
        {"label": 0, "cls": "longitudinal_crack", "conf": 0.30, "xyxy": (11, 65, 21, 120)},
        {"label": 3, "cls": "pothole", "conf": 0.50, "xyxy": (100, 100, 140, 140)},
    ]
    out = merge_collinear_cracks(dets, max_gap=12)
    cracks = [d for d in out if d["cls"] == "longitudinal_crack"]
    assert len(cracks) == 1
    assert cracks[0]["xyxy"] == (10, 10, 21, 120)
    assert cracks[0]["conf"] == 0.40
    assert any(d["cls"] == "pothole" for d in out)
