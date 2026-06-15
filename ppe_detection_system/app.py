"""
PPE detection entry point (backward-compatible shim).

Full implementation lives in the detection/ package.
Run: python app.py
"""
import sys

# Apply YOLO / PyTorch compatibility patches before any model load
import detection.model_loader  # noqa: F401

from detection.runner import main

# Re-exports used by violations_log backfill, train_ppe.py, and legacy imports
from detection.constants import (  # noqa: F401
    PERSON_DETECTED_VIOLATION_LABEL,
            VEHICLE_DETECTED_VIOLATION_LABEL,
    VIOLATION_CLASS_MAP,
)
from detection.detections import extract_detections, get_person_detections  # noqa: F401
from detection.ppe_rules import get_violation_types_from_results  # noqa: F401
from detection.snapshots import save_violation_image  # noqa: F401
from detection.tracking import refresh_reported_persons  # noqa: F401
from detection.zones import get_area_rule_for_person  # noqa: F401

if __name__ == "__main__":
    ok = main()
    sys.exit(0 if ok is not False else 1)
