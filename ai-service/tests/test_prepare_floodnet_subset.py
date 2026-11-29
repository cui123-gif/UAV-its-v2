import numpy as np
import pytest

from prepare_floodnet_subset import flood_boxes


def test_converts_road_water_components_and_ignores_open_water():
    mask = np.full((100, 200), 4, dtype=np.uint8)
    mask[10:30, 20:60] = 3
    mask[50:60, 150:190] = 5

    assert flood_boxes(mask) == [(0.2, 0.2, 0.2, 0.2)]


def test_distinguishes_tiny_flood_masks_from_known_clear_roads():
    mask = np.full((100, 100), 4, dtype=np.uint8)
    assert flood_boxes(mask) == []

    mask[50, 50] = 3
    assert flood_boxes(mask) is None


def test_rejects_rgb_or_invalid_classes():
    with pytest.raises(ValueError):
        flood_boxes(np.zeros((5, 5, 3), dtype=np.uint8))

    with pytest.raises(ValueError):
        flood_boxes(np.full((5, 5), 255, dtype=np.uint8))


def test_preserves_labeled_publisher_splits_and_discards_open_water(monkeypatch):
    from io import BytesIO
    from zipfile import ZipFile

    image_module = pytest.importorskip("PIL.Image")
    import prepare_floodnet_subset as prep

    monkeypatch.setattr(prep, "SPLIT_LIMITS", dict.fromkeys(("train", "val", "test"), (1, 4)))
    buffer = BytesIO()
    with ZipFile(buffer, "w") as writer:
        for split_index, split in enumerate(("train", "val", "test")):
            for offset, category in enumerate((3, 4, 5)):
                mask_file = BytesIO()
                mask = np.full((32, 32), category, dtype=np.uint8)
                image_module.fromarray(mask).save(mask_file, format="PNG")
                image_id = f"{split_index + 1}{offset}"
                writer.writestr(f"{split}/{split}-label-img/{image_id}_lab.png", mask_file.getvalue())
    with ZipFile(buffer) as source:
        samples = prep.select_floodnet(source)
    assert {split: [sample[0] for sample in rows] for split, rows in samples.items()} == {
        "train": ["10", "11"], "val": ["20", "21"], "test": ["30", "31"],
    }
