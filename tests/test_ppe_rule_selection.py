import os
import sys

ROOT = os.path.dirname(os.path.dirname(__file__))
BACKEND = os.path.join(ROOT, "backend")
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

from detection_areas import normalize_detection_areas


def test_specific_ppe_rule_ids_are_preserved_in_normalized_areas():
    areas = [
        {
            "id": "area_1",
            "name": "Area 1",
            "points": [
                {"x": 0, "y": 0},
                {"x": 100, "y": 0},
                {"x": 100, "y": 100},
                {"x": 0, "y": 100},
            ],
            "rules": ["no_helmet", "no_vest"],
        }
    ]

    normalized = normalize_detection_areas(areas, bounds=None, default_rules=["ppe"])

    assert len(normalized) == 1
    assert normalized[0]["rules"] == ["no_helmet", "no_vest"]
