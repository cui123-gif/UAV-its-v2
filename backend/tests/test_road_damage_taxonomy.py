from app.core.constants import CATEGORIES, CLS_BASE_LEVEL
from app.models.inspection import Detection


def test_trained_classes_have_business_names_and_review_levels():
    expected = {
        "longitudinal_crack": ("纵向裂缝", 2),
        "transverse_crack": ("横向裂缝", 2),
        "alligator_crack": ("网裂", 3),
        "pothole": ("坑槽", 3),
    }
    for cls, (name, level) in expected.items():
        item = next(value for value in CATEGORIES.values() if value["cls"] == cls)
        assert item["name"] == name
        assert item["category"] == "B"
        assert CLS_BASE_LEVEL[cls] == level
        assert Detection(cls=cls).to_dict()["cls_name"] == name
