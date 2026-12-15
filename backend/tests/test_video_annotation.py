import cv2
import numpy as np

from app.services.video_annotation import BoxTracker, draw_detections


def test_tracker_keeps_id_for_overlapping_box_and_resets_for_new_object():
    tracker = BoxTracker()
    first = tracker.update([{"cls": "pothole", "bbox": [.1, .1, .2, .2], "conf": .9}])
    second = tracker.update([{"cls": "pothole", "bbox": [.12, .1, .2, .2], "conf": .9}])
    third = tracker.update([{"cls": "pothole", "bbox": [.7, .7, .2, .2], "conf": .9}])
    assert first[0]["track_id"] == second[0]["track_id"]
    assert third[0]["track_id"] != first[0]["track_id"]


def test_tracker_recovers_a_moving_box_after_a_missed_frame():
    tracker = BoxTracker()

    def at(x):
        return {"cls": "pothole", "bbox": [x, .2, .14, .12], "conf": .91}

    (first,) = tracker.update([at(.10)])
    (next_frame,) = tracker.update([at(.17)])
    assert tracker.update([]) == []
    (recovered,) = tracker.update([at(.31)])

    assert first["track_id"] == next_frame["track_id"] == recovered["track_id"]
    assert recovered["bbox"] == at(.31)["bbox"]


def test_tracker_matches_strongest_pair_before_ambiguous_detections():
    tracker = BoxTracker()

    def at(x):
        return {"cls": "pothole", "bbox": [x, .2, .20, .12], "conf": .91}

    left, right = tracker.update([at(.10), at(.27)])
    ambiguous, left_again = tracker.update([at(.16), at(.11)])

    assert (ambiguous["track_id"], left_again["track_id"]) == (right["track_id"], left["track_id"])


def test_draw_detections_changes_pixels_inside_box():
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    result = draw_detections(frame, [{"cls": "pothole", "bbox": [.1, .1, .3, .3], "conf": .9, "track_id": 1}])
    assert result.shape == frame.shape
    assert np.any(result != frame)
    assert np.all(frame == 0)
