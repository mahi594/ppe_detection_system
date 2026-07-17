"""PPE violation logic: helmet, vest, mask, glasses per person."""
import cv2
import numpy as np

from config.settings import (
    ENABLE_HELMET_COLOR_HEURISTIC,
    HARDHAT_MIN_CONFIDENCE,
    HARDHAT_HEAD_OVERLAP_THRESHOLD,
    HARDHAT_SKIN_RATIO_THRESHOLD,
    HARDHAT_MAX_MEAN_SATURATION,
    NO_HELMET_MIN_CONFIDENCE,
    NO_VEST_MIN_CONFIDENCE,
    NO_MASK_MIN_CONFIDENCE,
    NO_GLASSES_MIN_CONFIDENCE,
    PERSON_MIN_CONFIDENCE,
)
from detection.constants import (
    VIOLATION_CLASS_MAP,
    POSITIVE_HARDHAT_KEYWORDS,
    POSITIVE_VEST_KEYWORDS,
    NEGATIVE_PPE_KEYWORDS,
    POSITIVE_VEST_MIN_CONFIDENCE,
)
from detection.geometry import (
    _normalize_label,
    _head_region_for_person,
    _torso_region_for_person,
    _face_region_for_person,
    _detection_overlaps_region,
    _intersection_area,
    _box_area,
)
from detection.detections import extract_detections

def _hardhat_looks_like_skin(frame, hardhat_box):
    """Return True when a hardhat ROI looks more like bare skin than PPE."""
    if not ENABLE_HELMET_COLOR_HEURISTIC:
        return False
    fh, fw = frame.shape[:2]
    x1, y1, x2, y2 = hardhat_box
    x1 = max(0, min(int(x1), fw - 1))
    y1 = max(0, min(int(y1), fh - 1))
    x2 = max(0, min(int(x2), fw))
    y2 = max(0, min(int(y2), fh))
    if x2 <= x1 or y2 <= y1:
        return False
    roi = frame[y1:y2, x1:x2]
    if roi.size == 0:
        return False

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    ycrcb = cv2.cvtColor(roi, cv2.COLOR_BGR2YCrCb)
    y = ycrcb[:, :, 0]
    cr = ycrcb[:, :, 1]
    cb = ycrcb[:, :, 2]
    skin_mask = (
        (y >= 80) & (cr >= 135) & (cr <= 180) & (cb >= 85) & (cb <= 135)
    )
    skin_ratio = float(np.mean(skin_mask))
    mean_saturation = float(np.mean(hsv[:, :, 1])) / 255.0
    return (
        skin_ratio >= HARDHAT_SKIN_RATIO_THRESHOLD
        and mean_saturation <= HARDHAT_MAX_MEAN_SATURATION
    )

def _is_positive_vest_label(label):
    label = _normalize_label(label)
    if _is_negative_ppe_label(label):
        return False
    return any(token in label for token in POSITIVE_VEST_KEYWORDS)


def filter_ppe_flags_for_rules(no_helmet, no_vest, no_glasses, no_mask, rule_ids=None):
    """Apply configured rule selection to the detected PPE flags."""
    if not rule_ids:
        return no_helmet, no_vest, no_glasses, no_mask
    selected = {str(r).strip().lower() for r in rule_ids if str(r).strip()}
    if not selected:
        return False, False, False, False
    if "ppe" in selected:
        return no_helmet, no_vest, no_glasses, no_mask
    return (
        bool(no_helmet and "no_helmet" in selected),
        bool(no_vest and "no_vest" in selected),
        bool(no_glasses and ("no_glasses" in selected or "no_gloves" in selected)),
        bool(no_mask and "no_mask" in selected),
    )


def _region_for_violation_key(key, person_box):
    if key == "no_helmet":
        return _head_region_for_person(person_box)
    if key == "no_vest":
        return _torso_region_for_person(person_box)
    return _face_region_for_person(person_box)

def _person_has_confident_hardhat(person, hardhat_detections):
    head = _head_region_for_person(person["box"])
    for hardhat in hardhat_detections:
        if hardhat["confidence"] < HARDHAT_MIN_CONFIDENCE:
            continue
        if _detection_overlaps_region(hardhat["box"], head):
            return True
    return False

def _is_positive_hardhat_label(label):
    label = _normalize_label(label)
    return any(token in label for token in POSITIVE_HARDHAT_KEYWORDS) and not _is_negative_ppe_label(label)

def get_violation_types_for_person(person, detections, frame=None, rule_ids=None):
    """PPE violation flags for one person only (not whole frame)."""
    no_helmet = no_vest = no_glasses = no_mask = False
    runtime_notes = []
    if not person:
        return no_helmet, no_vest, no_glasses, no_mask, runtime_notes

    person_box = person["box"]
    hardhat_detections = [d for d in detections if _is_positive_hardhat_label(d["label"])]
    has_hardhat = _person_has_confident_hardhat(person, hardhat_detections)
    has_vest = _person_has_confident_vest(person, detections)

    for detection in detections:
        label = detection["label"]
        conf = detection["confidence"]
        box = detection["box"]
        for key, keywords in VIOLATION_CLASS_MAP.items():
            if not any(kw in label for kw in keywords):
                continue
            region = _region_for_violation_key(key, person_box)
            if not _detection_overlaps_region(box, region):
                continue
            if key == "no_helmet" and conf >= NO_HELMET_MIN_CONFIDENCE:
                no_helmet = True
            elif key == "no_vest" and conf >= NO_VEST_MIN_CONFIDENCE:
                no_vest = True
            elif key in {"no_glasses", "no_gloves"} and conf >= NO_GLASSES_MIN_CONFIDENCE:
                no_glasses = True
            elif key == "no_mask" and conf >= NO_MASK_MIN_CONFIDENCE:
                no_mask = True

    if has_hardhat:
        no_helmet = False
    elif frame is not None and not has_hardhat:
        if _person_has_suspicious_hardhat(frame, person, hardhat_detections):
            no_helmet = True
            runtime_notes.append("Helmet override: suspicious hardhat on person")

    if has_vest:
        no_vest = False

    no_helmet, no_vest, no_glasses, no_mask = filter_ppe_flags_for_rules(
        no_helmet, no_vest, no_glasses, no_mask, rule_ids
    )
    return no_helmet, no_vest, no_glasses, no_mask, runtime_notes

def _person_has_confident_vest(person, detections):
    torso = _torso_region_for_person(person["box"])
    for det in detections:
        if not _is_positive_vest_label(det["label"]):
            continue
        if det["confidence"] < POSITIVE_VEST_MIN_CONFIDENCE:
            continue
        if _detection_overlaps_region(det["box"], torso):
            return True
    return False

def person_has_ppe_violation(person, detections, frame=None, rule_ids=None):
    nh, nv, ng, nm, _ = get_violation_types_for_person(person, detections, frame, rule_ids=rule_ids)
    return nh or nv or ng or nm

def _person_has_suspicious_hardhat(frame, person_detection, hardhat_detections):
    """Return True when all matched hardhat detections for a person look like bare head."""
    person_box = person_detection["box"]
    head_box = _head_region_for_person(person_box)
    matched_hardhats = []
    suspicious_matches = 0
    for hardhat in hardhat_detections:
        if hardhat["confidence"] < HARDHAT_MIN_CONFIDENCE:
            continue
        overlap = _intersection_area(hardhat["box"], head_box)
        hardhat_area = _box_area(hardhat["box"])
        if hardhat_area <= 0:
            continue
        if (overlap / hardhat_area) < HARDHAT_HEAD_OVERLAP_THRESHOLD:
            continue
        matched_hardhats.append(hardhat)
        if _hardhat_looks_like_skin(frame, hardhat["box"]):
            suspicious_matches += 1
    return bool(matched_hardhats) and suspicious_matches == len(matched_hardhats)

def get_violation_types_from_results(results, frame=None, rule_ids=None):
    """Frame-level PPE flags: OR across all detected persons (per-person logic)."""
    detections = extract_detections(results)
    zone_persons = [
        d for d in detections
        if d["confidence"] >= PERSON_MIN_CONFIDENCE
        and any(kw in d["label"] for kw in PERSON_CLASS_KEYWORDS)
    ]
    if not zone_persons:
        return False, False, False, False, []
    nh, nv, ng, nm, _violators, notes = get_zone_ppe_violations(
        zone_persons, detections, frame, rule_ids=rule_ids
    )
    return nh, nv, ng, nm, notes

def get_zone_ppe_violations(zone_persons, detections, frame=None, rule_ids=None):
    """
    Aggregate PPE flags across people in zone (OR per flag).
    Returns flags plus list of persons who have any PPE violation.
    """
    no_helmet = no_vest = no_glasses = no_mask = False
    all_notes = []
    violators = []
    for person in zone_persons or []:
        nh, nv, ng, nm, notes = get_violation_types_for_person(
            person, detections, frame, rule_ids=rule_ids
        )
        if nh or nv or ng or nm:
            violators.append(person)
            no_helmet = no_helmet or nh
            no_vest = no_vest or nv
            no_glasses = no_glasses or ng
            no_mask = no_mask or nm
            all_notes.extend(notes)
    return no_helmet, no_vest, no_glasses, no_mask, violators, all_notes

def _is_negative_ppe_label(label):
    label = _normalize_label(label)
    return any(token in label for token in NEGATIVE_PPE_KEYWORDS)

