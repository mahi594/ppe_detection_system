import cv2
import sys
import torch
from types import ModuleType # used to dynamically create fake Python modules

# Allow loading checkpoints that reference old 'ultralytics.yolo' module path
# (e.g. Construction-PPE-Detection ppe.pt). Map to current ultralytics.nn.
def _register_ultralytics_yolo_compat():
    if "ultralytics.yolo" in sys.modules:
        return
    try:
        from ultralytics import nn
        import ultralytics.utils as ul_utils
        yolo = ModuleType("ultralytics.yolo")
        yolo.__path__ = []  # so Python treats it as a package (e.g. for ultralytics.yolo.utils)
        yolo.v8 = ModuleType("ultralytics.yolo.v8")
        yolo.v8.detect = ModuleType("ultralytics.yolo.v8.detect")
        yolo.v8.detect.DetectionModel = nn.tasks.DetectionModel
        yolo.v8.modules = ModuleType("ultralytics.yolo.v8.modules")
        yolo.v8.modules.block = nn.modules.block
        yolo.v8.modules.conv = nn.modules.conv
        yolo.v8.modules.head = nn.modules.head
        for name in dir(nn.modules):
            if not name.startswith("_"):
                setattr(yolo.v8.modules, name, getattr(nn.modules, name))
        yolo.utils = ul_utils
        sys.modules["ultralytics.yolo"] = yolo
        sys.modules["ultralytics.yolo.v8"] = yolo.v8
        sys.modules["ultralytics.yolo.v8.detect"] = yolo.v8.detect
        sys.modules["ultralytics.yolo.v8.modules"] = yolo.v8.modules
        sys.modules["ultralytics.yolo.v8.modules.block"] = nn.modules.block
        sys.modules["ultralytics.yolo.v8.modules.conv"] = nn.modules.conv
        sys.modules["ultralytics.yolo.v8.modules.head"] = nn.modules.head
        sys.modules["ultralytics.yolo.utils"] = ul_utils
    except Exception:
        pass

_register_ultralytics_yolo_compat()

# Fix for PyTorch 2.6+ weights_only security feature
# Patch ultralytics torch_safe_load to use weights_only=False for trusted model files
def patch_ultralytics_loader():
    """Patch ultralytics to work with PyTorch 2.6+ security changes"""
    try:
        from ultralytics.nn import tasks
        
        # Store original function
        original_torch_safe_load = tasks.torch_safe_load
        
        # Create patched version
        def patched_torch_safe_load(file):
            """Patched version that uses weights_only=False for trusted YOLOv8 models"""
            # Use weights_only=False for trusted model files from GitHub
            # This is safe since we're loading from a known trusted source
            return torch.load(file, map_location='cpu', weights_only=False), file
        
        # Apply patch
        tasks.torch_safe_load = patched_torch_safe_load
    except (ImportError, AttributeError):
        # If patching fails, continue - newer ultralytics versions may handle this
        pass

# Apply patch before importing YOLO
patch_ultralytics_loader()

from ultralytics import YOLO

#Load config.py, class name mappings, and other constants
from config import (
    VIDEO_SOURCE,
    CONFIDENCE_THRESHOLD,
    PERSON_MIN_CONFIDENCE,
    NO_HELMET_MIN_CONFIDENCE,
    NO_VEST_MIN_CONFIDENCE,
    NO_MASK_MIN_CONFIDENCE,
    NO_GLASSES_MIN_CONFIDENCE,
    HELMET_CONFIRM_WINDOW_FRAMES,
    HELMET_CONFIRM_REQUIRED_FRAMES,
    VEST_CONFIRM_WINDOW_FRAMES,
    VEST_CONFIRM_REQUIRED_FRAMES,
    MASK_CONFIRM_WINDOW_FRAMES,
    MASK_CONFIRM_REQUIRED_FRAMES,
    GLASSES_CONFIRM_WINDOW_FRAMES,
    GLASSES_CONFIRM_REQUIRED_FRAMES,
    ENABLE_HELMET_COLOR_HEURISTIC,
    HARDHAT_MIN_CONFIDENCE,
    HARDHAT_HEAD_REGION_RATIO,
    HARDHAT_HEAD_OVERLAP_THRESHOLD,
    HARDHAT_SKIN_RATIO_THRESHOLD,
    HARDHAT_MAX_MEAN_SATURATION,
    ENABLE_EMAIL_ALERTS,
    EMAIL_COOLDOWN_SEC,
    SAME_PERSON_THRESHOLD,
    PERSON_LEFT_FRAME_SEC,
    PERSON_LEFT_FRAME_SEC_FILE,
    ONE_PPE_SNAPSHOT_PER_VIDEO_FILE,
    REPORTED_PERSON_IOU_THRESHOLD,
    NEW_PERSON_MIN_DISTANCE_FRAC,
    PERSON_SCENE_COOLDOWN_SEC,
    PER_PERSON_VIOLATION_TRACKING,
    ENABLE_SCENE_BREAK_RESET,
    SCENE_BREAK_NO_PERSON_SEC,
    ENABLE_SCENE_BREAK_VISUAL_RESET,
    SCENE_BREAK_VISUAL_CORRELATION,
    SCENE_MIN_SECONDS_BETWEEN_SAVES,
    SEGMENT_MAX_VEHICLE_VIOLATIONS,
    CLEAR_REPORTED_PERSONS_ON_SCENE_BREAK,
    REPORTED_PERSON_DUPLICATE_IOU_THRESHOLD,
    SAME_VEHICLE_THRESHOLD,
    VEHICLE_LEFT_FRAME_SEC,
    LOCATION_NAME,
    CLIP_FPS,
    CLIP_PRE_SEC,
    CLIP_POST_SEC,
)
import os
import re
import signal
import time
import uuid
import queue
import threading
import ctypes
from collections import deque
import numpy as np
from datetime import datetime
import requests
from urllib.parse import urlparse #Used for parsing camera URLs.

def check_opencv_gui():
    """Check if OpenCV GUI (cv2.imshow) is available"""
    try:
        # Try to create a test window
        test_img = cv2.imread("test.jpg") if os.path.exists("test.jpg") else None
        if test_img is None:
            test_img = np.zeros((100, 100, 3), dtype=np.uint8)
        cv2.namedWindow("test", cv2.WINDOW_NORMAL)
        cv2.imshow("test", test_img)
        cv2.waitKey(1)
        cv2.destroyWindow("test")
        return True
    except cv2.error:
        return False


def _get_screen_size():
    """Return primary screen size as (width, height), or None when unavailable."""
    try:
        user32 = ctypes.windll.user32
        return int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))
    except Exception:
        return None

#fit in every screen
def _resize_for_display(frame, max_w, max_h):
    """Resize frame to fit inside max_w x max_h while preserving aspect ratio."""
    h, w = frame.shape[:2]
    if w <= 0 or h <= 0:
        return frame
    scale = min(max_w / float(w), max_h / float(h), 1.0)
    if scale >= 1.0:
        return frame
    new_w = max(1, int(w * scale))
    new_h = max(1, int(h * scale))
    return cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)

def save_frame(frame, frame_count, output_dir="output_frames"):
    """Save frame to file as fallback when GUI is not available"""
    os.makedirs(output_dir, exist_ok=True)
    filename = os.path.join(output_dir, f"frame_{frame_count:06d}.jpg")
    cv2.imwrite(filename, frame)
    return filename

VIOLATIONS_DIR = "violations"

# Map model class names to dashboard categories (case-insensitive substring match)
# Supports: Hansung-Cho/yolov8-ppe-detection (No-Hardhat, No-Safety Vest, No-Mask)
# and other PPE models with no helmet/vest/glasses or mask.
VIOLATION_CLASS_MAP = {
    "no_helmet": [
        "no helmet", "no_helmet", "without helmet", "missing helmet", "helmet off",
        "no-hardhat", "no hardhat", "no_hardhat", "without hardhat",
    ],
    "no_vest": [
        "no vest", "no_vest", "without vest", "missing vest", "vest off", "no safety vest",
        "no-safety vest", "no safety vest", "no_safety_vest", "without safety vest",
    ],
    "no_glasses": [
        "no glasses", "no_glasses", "noglasses", "no glass", "no_glass",
        "without glasses", "without_glasses", "withoutglass", "withoutglasss",
        "missing glasses", "missing_glasses",
        "no goggles", "no_goggles", "without goggles", "goggles off",
        "no eye protection", "no_eye_protection", "without eye protection",
        "no eye", "no_eyes", "no eyewear", "without eyewear",
    ],
    "no_mask": [
        "no mask", "no_mask", "no-mask", "without mask", "missing mask",
        "mask off", "no face mask", "without face mask",
    ],
}

# Class name keywords that indicate a human/person detection (required in frame before raising violations)
PERSON_CLASS_KEYWORDS = ["person", "human", "worker", "people", "man", "woman"]
VEHICLE_CLASS_KEYWORDS = [
    "machinery", "vehicle", "truck", "car", "bus", "van", "excavator",
    "forklift", "loader", "crane", "bulldozer", "dozer",
]
PERSON_DETECTED_VIOLATION_LABEL = "Violation - person is detected in the restricted area"
VEHICLE_DETECTED_VIOLATION_LABEL = "Vehicle detected"
POSITIVE_HARDHAT_KEYWORDS = ["hardhat", "hard hat", "helmet"]
POSITIVE_VEST_KEYWORDS = ["safety vest", "vest", "high-vis", "high vis"]
NEGATIVE_PPE_KEYWORDS = ["no ", "no-", "no_", "without", "missing"]
POSITIVE_VEST_MIN_CONFIDENCE = 0.4


def _normalize_label(label):
    return (label or "").strip().lower()


def _is_negative_ppe_label(label):
    label = _normalize_label(label)
    return any(token in label for token in NEGATIVE_PPE_KEYWORDS)


def _is_positive_hardhat_label(label):
    label = _normalize_label(label)
    return any(token in label for token in POSITIVE_HARDHAT_KEYWORDS) and not _is_negative_ppe_label(label)


def _is_positive_vest_label(label):
    label = _normalize_label(label)
    if _is_negative_ppe_label(label):
        return False
    return any(token in label for token in POSITIVE_VEST_KEYWORDS)


def _torso_region_for_person(person_box):
    """Middle body region for vest checks."""
    x1, y1, x2, y2 = person_box
    height = max(1.0, y2 - y1)
    return (x1, y1 + height * 0.2, x2, y1 + height * 0.85)


def _face_region_for_person(person_box):
    """Upper face region for mask/glasses checks."""
    x1, y1, x2, y2 = person_box
    height = max(1.0, y2 - y1)
    return (x1 + (x2 - x1) * 0.15, y1 + height * 0.08, x2 - (x2 - x1) * 0.15, y1 + height * 0.42)


def _region_for_violation_key(key, person_box):
    if key == "no_helmet":
        return _head_region_for_person(person_box)
    if key == "no_vest":
        return _torso_region_for_person(person_box)
    return _face_region_for_person(person_box)


def _detection_overlaps_region(detection_box, region, min_frac=0.25):
    inter = _intersection_area(detection_box, region)
    det_area = _box_area(detection_box)
    if det_area <= 0:
        return False
    return (inter / det_area) >= min_frac


def _person_has_confident_hardhat(person, hardhat_detections):
    head = _head_region_for_person(person["box"])
    for hardhat in hardhat_detections:
        if hardhat["confidence"] < HARDHAT_MIN_CONFIDENCE:
            continue
        if _detection_overlaps_region(hardhat["box"], head):
            return True
    return False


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


def get_violation_types_for_person(person, detections, frame=None):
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
            elif key == "no_glasses" and conf >= NO_GLASSES_MIN_CONFIDENCE:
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

    return no_helmet, no_vest, no_glasses, no_mask, runtime_notes


def get_zone_ppe_violations(zone_persons, detections, frame=None):
    """
    Aggregate PPE flags across people in zone (OR per flag).
    Returns flags plus list of persons who have any PPE violation.
    """
    no_helmet = no_vest = no_glasses = no_mask = False
    all_notes = []
    violators = []
    for person in zone_persons or []:
        nh, nv, ng, nm, notes = get_violation_types_for_person(person, detections, frame)
        if nh or nv or ng or nm:
            violators.append(person)
            no_helmet = no_helmet or nh
            no_vest = no_vest or nv
            no_glasses = no_glasses or ng
            no_mask = no_mask or nm
            all_notes.extend(notes)
    return no_helmet, no_vest, no_glasses, no_mask, violators, all_notes


def person_has_ppe_violation(person, detections, frame=None):
    nh, nv, ng, nm, _ = get_violation_types_for_person(person, detections, frame)
    return nh or nv or ng or nm


def _frame_scene_signature(frame, size=(64, 64)):
    """Compact color histogram for scene-change detection between stitched clips."""
    small = cv2.resize(frame, size)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
    cv2.normalize(hist, hist)
    return hist


def _scene_histogram_similarity(sig_a, sig_b):
    return float(cv2.compareHist(sig_a, sig_b, cv2.HISTCMP_CORREL))


def _clear_confirmation_histories(
    helmet_history,
    vest_history,
    mask_history,
    glasses_history,
    person_detected_history,
    vehicle_detected_history,
):
    helmet_history.clear()
    vest_history.clear()
    mask_history.clear()
    glasses_history.clear()
    person_detected_history.clear()
    vehicle_detected_history.clear()


def extract_detections(results):
    """Return normalized detections with labels, confidences, and boxes."""
    if len(results[0].boxes) == 0:
        return []
    names = results[0].names or {}
    try:
        xyxy = results[0].boxes.xyxy.cpu().numpy() #boundary boxes and .cpu as yolo gives in gpu
        cls_ids = results[0].boxes.cls.cpu().numpy().astype(int) #get the class ids (Hardhat,NO-Mask,Person)
        confs = results[0].boxes.conf.cpu().numpy() #confidence scores
    except Exception:
        return []
    detections = []
    for box, cid, conf in zip(xyxy, cls_ids, confs):
        detections.append({
            "label": _normalize_label(names.get(int(cid))),
            "confidence": float(conf),
            "box": tuple(float(v) for v in box),
        })
    return detections


def _intersection_area(box_a, box_b): #detect overlap between two boxes
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    ix1 = max(ax1, bx1)
    iy1 = max(ay1, by1)
    ix2 = min(ax2, bx2)
    iy2 = min(ay2, by2)
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    return float(ix2 - ix1) * float(iy2 - iy1)


def _box_area(box):  #calculate the box area
    x1, y1, x2, y2 = box
    return max(0.0, float(x2 - x1)) * max(0.0, float(y2 - y1))


def _head_region_for_person(person_box):
    """Approximate the head region as the upper middle portion of a person box."""
    x1, y1, x2, y2 = person_box
    width = max(1.0, x2 - x1)
    height = max(1.0, y2 - y1)
    inset_x = width * 0.15
    head_height = height * HARDHAT_HEAD_REGION_RATIO
    return (
        x1 + inset_x,
        y1,
        x2 - inset_x,
        min(y2, y1 + head_height),
    )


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


def draw_runtime_notes(frame, notes):
    """Overlay short runtime notes below the main PPE violation heading."""
    if not notes:
        return frame
    y = 125
    for note in notes:
        cv2.putText(frame, note, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
        y += 24
    return frame

def frame_has_person(results):
    """Return True only if at least one detection is a person/human. Ignore frames with only machinery, cones, etc."""
    for detection in extract_detections(results):
        if detection["confidence"] < PERSON_MIN_CONFIDENCE:
            continue
        if any(kw in detection["label"] for kw in PERSON_CLASS_KEYWORDS):
            return True
    return False

def get_violation_types_from_results(results, frame=None):
    """Frame-level PPE flags: OR across all detected persons (per-person logic)."""
    detections = extract_detections(results)
    zone_persons = [
        d for d in detections
        if d["confidence"] >= PERSON_MIN_CONFIDENCE
        and any(kw in d["label"] for kw in PERSON_CLASS_KEYWORDS)
    ]
    if not zone_persons:
        return False, False, False, False, []
    nh, nv, ng, nm, _violators, notes = get_zone_ppe_violations(zone_persons, detections, frame)
    return nh, nv, ng, nm, notes

def _box_iou(box_a, box_b): #How much two boxes overlap (0 = none, 1 = same box).
    inter = _intersection_area(box_a, box_b)
    if inter <= 0:
        return 0.0
    union = _box_area(box_a) + _box_area(box_b) - inter
    if union <= 0:
        return 0.0
    return inter / union


def _box_center(box):
    x1, y1, x2, y2 = box
    return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)


def _center_distance(box_a, box_b): #Straight-line distance between two box centers.
    ax, ay = _box_center(box_a)
    bx, by = _box_center(box_b)
    return ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5


def get_person_detections(results):
    """Return deduplicated person detections sorted by area/confidence."""
    person_detections = [
        d for d in extract_detections(results)
        if any(kw in d["label"] for kw in PERSON_CLASS_KEYWORDS)
    ]
    person_detections.sort(
        key=lambda d: (_box_area(d["box"]), d["confidence"]),
        reverse=True,
    )
    unique = []
    for detection in person_detections:
        if any(_box_iou(detection["box"], kept["box"]) >= REPORTED_PERSON_DUPLICATE_IOU_THRESHOLD for kept in unique):
            continue
        unique.append(detection)
    return unique


def get_primary_person_detection(results):
    """Return the most stable person box for duplicate suppression."""
    persons = get_person_detections(results)
    return persons[0] if persons else None


def _person_center_in_bounds(person_box, bounds, frame_w, frame_h):
    """Check if a person's center lies inside normalized area bounds [x1, y1, x2, y2]."""
    if frame_w <= 0 or frame_h <= 0:
        return False
    x1, y1, x2, y2 = person_box
    cx = ((x1 + x2) / 2.0) / frame_w
    cy = ((y1 + y2) / 2.0) / frame_h
    bx1, by1, bx2, by2 = [float(b) for b in (bounds or [0, 0, 1, 1])[:4]]
    return bx1 <= cx <= bx2 and by1 <= cy <= by2


def _normalized_zone_area(bounds):
    """Area of a zone in normalized 0–1 coordinates."""
    bx1, by1, bx2, by2 = [float(b) for b in (bounds or [0, 0, 1, 1])[:4]]
    return max(0.0, bx2 - bx1) * max(0.0, by2 - by1)


def get_area_rule_for_person(person_box, areas, frame_w, frame_h):
    """
    Decide which rule applies to a person based on camera setup zones.
    Detection uses the camera's active zone from Camera Setup when set.
    When multiple zones overlap, the smallest containing zone wins.
    """
    if not areas:
        return "ppe"
    matches = []
    for area in areas:
        bounds = area.get("bounds") or [0, 0, 1, 1]
        rule = (area.get("rule") or "ppe").strip().lower()
        if not _person_center_in_bounds(person_box, bounds, frame_w, frame_h):
            continue
        if rule not in ("ppe", "person_detected", "vehicle_detected", "person_out_of_lane"):
            continue
        matches.append((rule, _normalized_zone_area(bounds)))
    if not matches:
        return "none"
    min_area = min(a for _, a in matches)
    tied = [rule for rule, area in matches if abs(area - min_area) < 1e-9]
    if "ppe" in tied:
        return "ppe"
    if "person_detected" in tied:
        return "person_detected"
    if "vehicle_detected" in tied:
        return "ppe"
    return tied[0]


def get_area_names_for_box(box, areas, frame_w, frame_h, rules=None):
    """Return area names whose bounds contain the center of the given box."""
    if not areas or box is None:
        return []
    rules_set = None
    if rules is not None:
        rules_set = {r.strip().lower() for r in rules}
    names = []
    for area in areas:
        rule = (area.get("rule") or "ppe").strip().lower()
        if rules_set is not None and rule not in rules_set:
            continue
        bounds = area.get("bounds") or [0, 0, 1, 1]
        if _person_center_in_bounds(box, bounds, frame_w, frame_h):
            n = (area.get("name") or "Area").strip() or "Area"
            if n not in names:
                names.append(n)
    return names


def format_violation_area_names(
    camera_areas,
    frame_w,
    frame_h,
    results,
    primary_person,
    vehicle_detected,
    person_detected,
    ppe_violation,
):
    """Human-readable zone(s) for email alerts."""
    if not camera_areas:
        return "Full frame"
    names = []
    if vehicle_detected:
        for vehicle in get_vehicle_detections(results):
            for n in get_area_names_for_box(
                vehicle["box"],
                camera_areas,
                frame_w,
                frame_h,
                rules=("vehicle_detected",),
            ):
                if n not in names:
                    names.append(n)
    if person_detected and primary_person:
        for n in get_area_names_for_box(
            primary_person["box"],
            camera_areas,
            frame_w,
            frame_h,
            rules=("person_detected",),
        ):
            if n not in names:
                names.append(n)
    if ppe_violation and primary_person:
        for n in get_area_names_for_box(
            primary_person["box"],
            camera_areas,
            frame_w,
            frame_h,
            rules=("ppe", "vehicle_detected", "person_out_of_lane"),
        ):
            if n not in names:
                names.append(n)
    if vehicle_detected and not names:
        for area in camera_areas:
            if (area.get("rule") or "").strip().lower() == "vehicle_detected":
                n = (area.get("name") or "Area").strip() or "Area"
                if n not in names:
                    names.append(n)
    return ", ".join(names) if names else "Not specified"


def get_vehicle_detections(results):
    """Return machinery/vehicle detections from YOLO results."""
    vehicles = []
    for detection in extract_detections(results):
        if detection["confidence"] < PERSON_MIN_CONFIDENCE:
            continue
        label = detection["label"]
        if any(kw in label for kw in VEHICLE_CLASS_KEYWORDS):
            vehicles.append(detection)
    return vehicles


def get_primary_vehicle_detection(results):
    """Return the most stable vehicle box for duplicate suppression."""
    vehicles = get_vehicle_detections(results)
    if not vehicles:
        return None
    vehicles.sort(
        key=lambda d: (_box_area(d["box"]), d["confidence"]),
        reverse=True,
    )
    unique = []
    for detection in vehicles:
        if any(_box_iou(detection["box"], kept["box"]) >= REPORTED_PERSON_DUPLICATE_IOU_THRESHOLD for kept in unique):
            continue
        unique.append(detection)
    return unique[0] if unique else None


def frame_has_vehicle_in_areas(results, areas, frame_w, frame_h):
    """True when a vehicle/machinery detection center lies in a vehicle_detected zone."""
    if not areas:
        return False
    vehicle_areas = [
        a for a in areas
        if (a.get("rule") or "").strip().lower() == "vehicle_detected"
    ]
    if not vehicle_areas:
        return False
    for vehicle in get_vehicle_detections(results):
        box = vehicle["box"]
        for area in vehicle_areas:
            bounds = area.get("bounds") or [0, 0, 1, 1]
            if _person_center_in_bounds(box, bounds, frame_w, frame_h):
                return True
    return False


def get_monitored_zone_persons(person_detections, areas, frame_w, frame_h):
    """Persons inside configured ppe / person_detected / vehicle_detected zones."""
    persons = list(person_detections or [])
    if not persons:
        return []
    if not areas:
        return persons
    matched = []
    for person in persons:
        rule = get_area_rule_for_person(person["box"], areas, frame_w, frame_h)
        if rule in ("ppe", "person_detected", "vehicle_detected"):
            matched.append(person)
    return matched


def _person_matches_tracked(
    person_detection,
    tracked_list,
    frame_width,
    frame_height,
    threshold_frac,
    left_frame_sec=None,
    ignore_stale=True,
):
    """True when this person box matches someone already reported and still active."""
    if person_detection is None:
        return False
    now = time.time()
    dist_limit = threshold_frac * min(frame_width, frame_height) if (frame_width and frame_height) else 100
    current_box = person_detection["box"]
    for tracked in tracked_list:
        if (
            not ignore_stale
            and left_frame_sec
            and now - tracked.get("last_seen", 0) > left_frame_sec
        ):
            continue
        tracked_box = tracked["box"]
        iou = _box_iou(current_box, tracked_box)
        dist = _center_distance(current_box, tracked_box)
        if iou >= REPORTED_PERSON_IOU_THRESHOLD or dist <= dist_limit:
            return True
    return False


def refresh_reported_persons(
    person_detections,
    reported_list,
    frame_width,
    frame_height,
    threshold_frac,
    left_frame_sec=None,
):
    """Update positions for matching reported tracks. Tracks are cleared only when the zone is empty."""
    now = time.time()
    dist_limit = threshold_frac * min(frame_width, frame_height) if (frame_width and frame_height) else 100
    active = [dict(t) for t in reported_list]
    matched_indices = set()

    for person in person_detections or []:
        current_box = person["box"]
        best_idx = None
        best_score = -1.0
        for idx, tracked in enumerate(active):
            if idx in matched_indices:
                continue
            tracked_box = tracked["box"]
            iou = _box_iou(current_box, tracked_box)
            dist = _center_distance(current_box, tracked_box)
            if iou >= REPORTED_PERSON_IOU_THRESHOLD or dist <= dist_limit:
                score = max(iou, 1.0 - min(1.0, dist / max(dist_limit, 1.0)))
                if score > best_score:
                    best_score = score
                    best_idx = idx
        if best_idx is not None:
            active[best_idx]["last_seen"] = now
            active[best_idx]["box"] = current_box
            active[best_idx]["confidence"] = person["confidence"]
            active[best_idx]["violation_saved"] = True
            matched_indices.add(best_idx)

    return active


def clear_reported_persons_if_zone_empty(reported_list, zone_empty_since, clear_after_sec, loop_now):
    """Drop all reported persons only after no one has been in a monitored zone long enough."""
    if not reported_list or zone_empty_since is None:
        return reported_list
    if (loop_now - zone_empty_since) >= clear_after_sec:
        return []
    return reported_list


def get_persons_for_area_rule(person_detections, areas, frame_w, frame_h, rule):
    """Return persons whose center lies in a zone with the given rule."""
    target = (rule or "").strip().lower()
    if not target:
        return list(person_detections or [])
    matched = []
    for person in person_detections or []:
        if get_area_rule_for_person(person["box"], areas, frame_w, frame_h) == target:
            matched.append(person)
    return matched


def get_genuinely_unreported_persons(
    person_detections,
    reported_list,
    frame_width,
    frame_height,
    threshold_frac,
    left_frame_sec,
    new_person_distance_frac,
):
    """
    Persons not yet reported. Ignores box jitter: an unmatched box only counts as
    new when its center is far from every active reported track.
    """
    persons = list(person_detections or [])
    if not persons:
        return []
    now = time.time()
    active = list(reported_list)
    if not active:
        return persons

    new_dist_min = new_person_distance_frac * min(frame_width, frame_height) if (frame_width and frame_height) else 100
    genuinely = []
    for person in persons:
        if _person_matches_tracked(
            person, active, frame_width, frame_height, threshold_frac, left_frame_sec, ignore_stale=True
        ):
            continue
        min_dist = min(_center_distance(person["box"], t["box"]) for t in active)
        if min_dist >= new_dist_min:
            genuinely.append(person)
    return genuinely


def _person_near_reported_violation(person, reported_list, frame_width, frame_height, threshold_frac):
    """True when this box is near someone who already received a violation snapshot."""
    saved = [t for t in (reported_list or []) if t.get("violation_saved")]
    if not saved:
        return False
    dist_limit = threshold_frac * min(frame_width, frame_height) if (frame_width and frame_height) else 100
    box = person["box"]
    for tracked in saved:
        tracked_box = tracked["box"]
        if _box_iou(box, tracked_box) >= REPORTED_PERSON_IOU_THRESHOLD:
            return True
        if _center_distance(box, tracked_box) <= dist_limit:
            return True
    return False


def expand_persons_near_anchors(anchor_persons, all_persons, frame_width, frame_height, threshold_frac):
    """Include extra person boxes that sit on/near an anchor (duplicate YOLO detections)."""
    anchors = list(anchor_persons or [])
    if not anchors:
        return anchors
    dist_limit = threshold_frac * min(frame_width, frame_height) if (frame_width and frame_height) else 100
    marked = list(anchors)
    for person in all_persons or []:
        if person in marked:
            continue
        if any(
            _box_iou(person["box"], a["box"]) >= REPORTED_PERSON_IOU_THRESHOLD
            or _center_distance(person["box"], a["box"]) <= dist_limit
            for a in anchors
        ):
            marked.append(person)
    return marked


def get_unreported_persons(
    person_detections,
    reported_list,
    frame_width,
    frame_height,
    threshold_frac,
    left_frame_sec=None,
    new_person_distance_frac=None,
):
    """Persons in frame who are not yet in the reported list (each person counted once)."""
    unreported = []
    near_reported_dist = None
    if frame_width and frame_height and threshold_frac is not None:
        near_reported_dist = threshold_frac * min(frame_width, frame_height)
    new_dist_min = None
    if new_person_distance_frac and frame_width and frame_height:
        new_dist_min = new_person_distance_frac * min(frame_width, frame_height)
    for person in person_detections or []:
        if _person_matches_tracked(
            person,
            reported_list,
            frame_width,
            frame_height,
            threshold_frac,
            left_frame_sec,
            ignore_stale=True,
        ):
            continue
        if _person_near_reported_violation(
            person, reported_list, frame_width, frame_height, threshold_frac
        ):
            continue
        if reported_list and near_reported_dist:
            min_dist = min(_center_distance(person["box"], t["box"]) for t in reported_list)
            if min_dist < near_reported_dist:
                continue
        if reported_list and new_dist_min:
            min_dist = min(_center_distance(person["box"], t["box"]) for t in reported_list)
            if min_dist < new_dist_min:
                continue
        unreported.append(person)
    return unreported


def register_reported_persons(
    person_detections,
    reported_list,
    frame_width=None,
    frame_height=None,
    threshold_frac=None,
    left_frame_sec=None,
):
    """Mark persons as reported after a snapshot is saved (merge nearby tracks)."""
    now = time.time()
    dist_limit = None
    if frame_width and frame_height and threshold_frac is not None:
        dist_limit = threshold_frac * min(frame_width, frame_height)

    for person in person_detections or []:
        merged = False
        if dist_limit and dist_limit > 0:
            best_idx = None
            best_dist = float("inf")
            for idx, tracked in enumerate(reported_list):
                if left_frame_sec and now - tracked["last_seen"] > left_frame_sec:
                    continue
                dist = _center_distance(person["box"], tracked["box"])
                if dist < best_dist:
                    best_dist = dist
                    best_idx = idx
            if best_idx is not None and best_dist <= dist_limit:
                reported_list[best_idx]["last_seen"] = now
                reported_list[best_idx]["box"] = person["box"]
                reported_list[best_idx]["confidence"] = person["confidence"]
                reported_list[best_idx]["violation_saved"] = True
                merged = True
        if not merged:
            reported_list.append({
                "last_seen": now,
                "box": person["box"],
                "confidence": person["confidence"],
                "violation_saved": True,
            })
    return reported_list


def refresh_reported_and_check_same(person_detection, reported_list, frame_width, frame_height, threshold_frac, left_frame_sec):
    """Legacy helper: refresh one person and return whether they match a reported track."""
    if person_detection is None:
        pruned = refresh_reported_persons([], reported_list, frame_width, frame_height, threshold_frac, left_frame_sec)
        return pruned, False
    updated = refresh_reported_persons(
        [person_detection], reported_list, frame_width, frame_height, threshold_frac, left_frame_sec
    )
    same_person = _person_matches_tracked(
        person_detection, updated, frame_width, frame_height, threshold_frac, left_frame_sec, ignore_stale=False
    )
    return updated, same_person

#Unique filename for parallel demo cameras and re-runs (avoids DB UNIQUE on image).
def _unique_violation_basename(location=None, extra_label=""):
    """Unique filename for parallel demo cameras and re-runs (avoids DB UNIQUE on image)."""
    now = datetime.now()
    loc = re.sub(r"[^A-Za-z0-9]+", "_", (location or "site").strip()).strip("_")[:16] or "site"
    parts = [
        "violation",
        now.strftime("%Y-%m-%d_%H-%M-%S"),
        f"{now.microsecond:06d}",
        loc,
        uuid.uuid4().hex[:6],
    ]
    if extra_label:
        safe = re.sub(r"[^A-Za-z0-9]+", "_", str(extra_label).strip()).strip("_")[:12]
        if safe:
            parts.insert(-1, safe)
    return "_".join(parts) + ".jpg"

#Save violation snapshot with date/time; return (full_path, datetime_str, image_basename).
def save_violation_image(
    annotated_frame,
    no_helmet=False,
    no_vest=False,
    no_glasses=False,
    no_mask=False,
    person_detected=False,
    vehicle_detected=False,
    extra_label="",
    location=None,
    camera_id=None,
):
    """Save violation snapshot with date/time; return (full_path, datetime_str, image_basename)."""
    import violations_log as vlog
    out_dir = vlog.VIOLATIONS_DIR
    os.makedirs(out_dir, exist_ok=True)
    now = datetime.now()
    date_time_str = now.strftime("%Y-%m-%d %H:%M:%S")
    active_loc = location if location is not None else LOCATION_NAME
    basename = _unique_violation_basename(active_loc, extra_label=extra_label)
    filename = os.path.join(out_dir, basename)
    n = 1
    while os.path.exists(filename):
        stem, ext = os.path.splitext(basename)
        filename = os.path.join(out_dir, f"{stem}_{n:03d}{ext}")
        n += 1
    img = annotated_frame.copy()
    h, w = img.shape[:2]
    cv2.putText(img, date_time_str, (10, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
    tags = []
    if vehicle_detected:
        cv2.putText(img, "VIOLATION", (10, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 2)
        cv2.putText(
            img,
            VEHICLE_DETECTED_VIOLATION_LABEL,
            (10, 88),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.58,
            (0, 165, 255),
            2,
        )
        tags.append(VEHICLE_DETECTED_VIOLATION_LABEL)
    elif person_detected:
        cv2.putText(img, "VIOLATION", (10, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 2)
        cv2.putText(
            img,
            "Person is detected in the restricted area",
            (10, 88),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.58,
            (0, 165, 255),
            2,
        )
        tags.append(PERSON_DETECTED_VIOLATION_LABEL)
    else:
        cv2.putText(img, "PPE VIOLATION", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 2)
        if no_helmet:
            tags.append("No Helmet")
        if no_vest:
            tags.append("No Vest")
        if no_glasses:
            tags.append("No Glasses")
        if no_mask:
            tags.append("No Mask")
        if tags:
            cv2.putText(img, " | ".join(tags), (10, 95), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 165, 255), 2)
    if not cv2.imwrite(filename, img):
        print(f"Warning: could not write violation snapshot to {filename}")
    basename = os.path.basename(filename)
    clip_basename = os.path.splitext(basename)[0] + "_clip.mp4"
    from violations_log import build_violation_summary

#Insert one violation row and store the image bytes in the database.
    summary = (
        VEHICLE_DETECTED_VIOLATION_LABEL
        if vehicle_detected
        else build_violation_summary(
            no_helmet, no_vest, no_glasses, no_mask, person_detected
        )
    )
    vlog.add_violation(
        date_time_str,
        basename,
        no_helmet=no_helmet,
        no_vest=no_vest,
        no_glasses=no_glasses,
        no_mask=no_mask,
        person_detected=person_detected,
        location=active_loc,
        camera_id=camera_id,
        clip=clip_basename,
        image_path=filename,
        violation_summary=summary,
    )
    return filename, date_time_str, basename, clip_basename

def _ffmpeg_executable():
    """Return ffmpeg path (bundled via imageio-ffmpeg, or on PATH)."""
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        pass
    import shutil
    return shutil.which("ffmpeg")


def _save_clip_opencv_fallback(frames, clip_path, fps, width, height):
    """Last resort when ffmpeg is unavailable (may not play in all browsers)."""
    w, h = width & ~1, height & ~1
    if w <= 0 or h <= 0:
        w, h = width, height
    out = None
    saved_path = clip_path
    for ext, fourcc in [(".mp4", "mp4v"), (".avi", "XVID")]:
        path = clip_path if clip_path.endswith(ext) else (os.path.splitext(clip_path)[0] + ext)
        out = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*fourcc), fps, (w, h))
        if out.isOpened():
            saved_path = path
            break
        out.release()
        out = None
    if out is None or not out.isOpened():
        print("Clip: could not open VideoWriter for", clip_path)
        return None
    for f in frames:
        if f.shape[1] != w or f.shape[0] != h:
            f = cv2.resize(f, (w, h))
        out.write(f)
    out.release()
    return os.path.basename(saved_path)


def _save_clip_h264_mp4(frames, clip_path, fps):
    """Encode frames to H.264 MP4 for browser playback. Returns basename or None."""
    import shutil
    import subprocess
    import tempfile

    if not frames:
        return None
    ffmpeg = _ffmpeg_executable()
    h, w = frames[0].shape[:2]
    w, h = w & ~1, h & ~1
    normed = []
    for f in frames:
        if f.shape[1] != w or f.shape[0] != h:
            f = cv2.resize(f, (w, h))
        normed.append(f)

    out_path = clip_path if clip_path.lower().endswith(".mp4") else os.path.splitext(clip_path)[0] + ".mp4"
    if ffmpeg:
        tmpdir = tempfile.mkdtemp(prefix="ppe_clip_")
        try:
            for i, f in enumerate(normed):
                cv2.imwrite(
                    os.path.join(tmpdir, f"frame_{i:06d}.jpg"),
                    f,
                    [cv2.IMWRITE_JPEG_QUALITY, 85],
                )
            result = subprocess.run(
                [
                    ffmpeg, "-y",
                    "-framerate", str(max(1, int(fps))),
                    "-i", os.path.join(tmpdir, "frame_%06d.jpg"),
                    "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    out_path,
                ],
                capture_output=True,
                timeout=600,
            )
            if result.returncode == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 0:
                return os.path.basename(out_path)
            if result.stderr:
                print("Clip ffmpeg:", result.stderr.decode("utf-8", errors="replace")[-400:])
        except Exception as e:
            print("Clip ffmpeg error:", e)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    print("Clip: ffmpeg unavailable — saving with OpenCV (may not play in browser). pip install imageio-ffmpeg")
    return _save_clip_opencv_fallback(normed, out_path, fps, w, h)


#Background thread: write pre_frames then post_queue frames to clip_path, then update violation.
def _write_clip_thread(pre_frames, clip_path, post_queue, width, height, fps, post_sec, image_basename, clip_basename):
    """Background thread: write pre_frames then post_queue frames to clip_path, then update violation."""
    import violations_log as vlog
    try:
        frames = list(pre_frames)
        target_post = int(post_sec * fps)
        for _ in range(target_post):
            try:
                frame = post_queue.get(timeout=post_sec + 10)
                if frame is None:
                    break
                frames.append(frame)
            except queue.Empty:
                break
        if not frames:
            print("Clip: no frames to save for", image_basename)
            return
        final_basename = _save_clip_h264_mp4(frames, clip_path, fps)
        if not final_basename:
            return
        vlog.update_violation_clip(image_basename, final_basename)
        print(f"Clip saved: {final_basename}")
    except Exception as e:
        import traceback
        print("Clip recording error:", e)
        traceback.print_exc()

#Test if the stream URL is accessible via HTTP
def test_stream_accessible(url):
    """Test if the stream URL is accessible via HTTP"""
    try:
        response = requests.get(url, stream=True, timeout=5)
        if response.status_code == 200:
            print(f"✓ Stream is accessible via HTTP (Status: {response.status_code})")
            return True
        else:
            print(f"✗ Stream returned status code: {response.status_code}")
            return False
    except requests.exceptions.RequestException as e:
        print(f"✗ Cannot access stream via HTTP: {e}")
        return False

class MJPEGStreamReader:
    """
    Read MJPEG stream over HTTP when OpenCV VideoCapture fails (e.g. on Windows).
    Parses multipart/x-mixed-replace or raw JPEG stream and yields frames.
    """
    def __init__(self, url, timeout=10):
        self.url = url
        self.timeout = timeout
        self._response = None
        self._stream = None
        self._buffer = b""
        self._frame_size = None  # (width, height) from first frame
        self._open()

    def _open(self):
        self._response = requests.get(self.url, stream=True, timeout=self.timeout)
        self._response.raise_for_status()
        self._stream = self._response.iter_content(chunk_size=8192)
        self._buffer = b""
        # Parse boundary from Content-Type if present
        ct = self._response.headers.get("Content-Type", "")
        self._boundary = None
        if "boundary=" in ct:
            self._boundary = ct.split("boundary=")[-1].strip().strip('"').encode()

    def _find_jpeg_in_buffer(self):
        # JPEG starts with FFD8, ends with FFD9
        start = self._buffer.find(b"\xff\xd8")
        if start == -1:
            return None, None
        end = self._buffer.find(b"\xff\xd9", start)
        if end == -1:
            return None, start  # keep from start for next time
        end += 2
        jpeg_data = self._buffer[start:end]
        self._buffer = self._buffer[end:]
        return jpeg_data, None

    def read(self):
        """Return (ret, frame) like cv2.VideoCapture.read()"""
        while True:
            jpeg_data, keep_from = self._find_jpeg_in_buffer()
            if jpeg_data:
                arr = np.frombuffer(jpeg_data, dtype=np.uint8)
                frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                if frame is not None:
                    self._frame_size = (frame.shape[1], frame.shape[0])
                    return True, frame
            if keep_from is not None:
                self._buffer = self._buffer[keep_from:]
            try:
                chunk = next(self._stream)
                if not chunk:
                    return False, None
                self._buffer += chunk
            except StopIteration:
                return False, None
            except Exception:
                return False, None

    def get(self, prop):
        """Emulate cv2.CAP_PROP_* for compatibility"""
        if self._frame_size is None:
            return 0
        if prop == cv2.CAP_PROP_FRAME_WIDTH:
            return float(self._frame_size[0])
        if prop == cv2.CAP_PROP_FRAME_HEIGHT:
            return float(self._frame_size[1])
        if prop == cv2.CAP_PROP_FPS:
            return 30.0
        return 0

    def release(self):
        if self._response is not None:
            try:
                self._response.close()
            except Exception:
                pass
            self._response = None
        self._stream = None

def open_ip_camera(url):
    """Try OpenCV first, then fall back to HTTP MJPEG stream reader"""
    print(f"Attempting to connect to IP camera: {url}")
    print("Testing stream accessibility...")
    test_stream_accessible(url)

    # Try OpenCV backends first
    backends = [
        (cv2.CAP_FFMPEG, "FFMPEG"),
        (cv2.CAP_ANY, "ANY"),
        (cv2.CAP_DSHOW, "DSHOW"),
    ]
    print(f"\nTrying URL: {url}")
    for backend_id, backend_name in backends:
        try:
            print(f"  Trying backend: {backend_name}...", end=" ")
            cap = cv2.VideoCapture(url, backend_id)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            ret, frame = cap.read()
            if cap.isOpened() and ret and frame is not None:
                print("Success! Using OpenCV")
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                return cap
            cap.release()
            print("Failed (cannot read frame)")
        except Exception as e:
            print(f"Error: {e}")
            try:
                cap.release()
            except Exception:
                pass

    # OpenCV failed: use HTTP MJPEG stream reader
    print("\nUsing HTTP MJPEG stream reader (OpenCV cannot open this stream on this system)...")
    try:
        reader = MJPEGStreamReader(url)
        ret, frame = reader.read()
        if ret and frame is not None:
            print("Success! Connected via HTTP MJPEG stream.")
            return reader
        reader.release()
    except Exception as e:
        print(f"HTTP MJPEG reader failed: {e}")
    return None

def main(source=None, location_name=None, camera_id=None, camera_name=None, show_gui=None, model=None):
    active_source = source if source is not None else VIDEO_SOURCE
    active_location = location_name if location_name is not None else LOCATION_NAME
    active_camera_id = (camera_id or "").strip()
    active_camera_name = (camera_name or "").strip()
    if not active_camera_name and active_camera_id:
        try:
            import camera_policies as cam_policies
            cam = cam_policies.get_camera(active_camera_id)
            if cam:
                active_camera_name = (cam.get("name") or "").strip()
        except Exception:
            pass
    if not active_camera_id and not active_camera_name:
        try:
            import camera_policies as cam_policies
            src_abs = os.path.normcase(os.path.abspath(str(active_source)))
            if os.path.isfile(src_abs):
                for cam in cam_policies.get_cameras():
                    cam_src = cam.get("source")
                    if not cam_src:
                        continue
                    try:
                        if os.path.normcase(os.path.abspath(str(cam_src))) == src_abs:
                            active_camera_id = (cam.get("id") or "").strip()
                            active_camera_name = (cam.get("name") or "").strip()
                            loc = (cam.get("location_name") or "").strip()
                            if loc:
                                active_location = loc
                            break
                    except (OSError, TypeError):
                        continue
        except Exception:
            pass
    if active_camera_id or active_camera_name:
        print(f"Camera: {active_camera_name or active_camera_id} (id={active_camera_id or 'n/a'})")
    if show_gui is None:
        show_gui = source is None

    if model is None:
        print("Loading PPE Detection model...")
        model = YOLO("models/best.pt")
        print("Model loaded successfully!")
    else:
        print("Using loaded PPE Detection model.")
    try:
        import email_alert
        if ENABLE_EMAIL_ALERTS and email_alert.is_email_configured():
            print(
                "Email alerts enabled for "
                f"{email_alert.email_alert_camera_filter_label()} "
                "(location, camera, area/zone, date & time)."
            )
            smtp_ok, smtp_msg = email_alert.verify_smtp_connection()
            if smtp_ok:
                print(smtp_msg)
            else:
                print(f"WARNING: {smtp_msg}")
                print("Violation emails will fail until SMTP is fixed. Use run_demo_cameras.py (not app.py alone).")
        elif not ENABLE_EMAIL_ALERTS:
            print("Email alerts disabled (set ENABLE_EMAIL_ALERTS = True in config.py to enable).")
        else:
            print("Email alerts disabled. Set SENDER_EMAIL, RECEIVER_EMAIL, EMAIL_PASSWORD in .env to enable.")
    except Exception:
        pass

    # Check if OpenCV GUI is available
    gui_available = show_gui and check_opencv_gui()
    if not gui_available:
        print("Warning: OpenCV GUI (cv2.imshow) is not available.")
        print("Frames will be saved to 'output_frames' directory instead.")
        print("To enable GUI, install: pip install opencv-contrib-python")
        print("Press Ctrl+C to stop processing.\n")
    else:
        print("GUI available. Press Q or Esc in the video window to quit.\n")
        cv2.namedWindow("PPE Detection System", cv2.WINDOW_NORMAL)

    # Initialize video capture
    print(f"\n{'='*60}")
    print(f"Connecting to video source: {active_source}")
    print(f"Location: {active_location}")
    print(f"{'='*60}\n")
    
    # For IP camera streams, try multiple methods (OpenCV then HTTP MJPEG reader)
    if isinstance(active_source, str) and ("http://" in active_source or "https://" in active_source or "rtsp://" in active_source):
        capture = open_ip_camera(active_source)
        if capture is None:
            print(f"\n{'='*60}")
            print("ERROR: Could not open IP camera stream")
            print(f"{'='*60}")
            print("\nTroubleshooting: Verify the URL works in a browser and check firewall/network.")
            return False
    else:
        # Local camera (integer index) or recorded video file (string path)
        if isinstance(active_source, str):
            print(f"Opening video file: {active_source}")
        else:
            print(f"Opening local camera: {active_source}")
        capture = cv2.VideoCapture(active_source)
        if not capture.isOpened():
            print(f"Error: Could not open video source: {active_source}")
            if isinstance(active_source, str) and not active_source.isdigit():
                print("For a video file, ensure the path is correct and the file exists (e.g. recorded_footage.mp4).")
            return False

    print("Video source opened successfully!")

    is_recorded_file = (
        isinstance(active_source, str)
        and not str(active_source).isdigit()
        and os.path.isfile(os.path.abspath(str(active_source)))
    )
    person_left_sec = PERSON_LEFT_FRAME_SEC_FILE if is_recorded_file else PERSON_LEFT_FRAME_SEC
    file_ppe_snapshot_saved = False
    file_vehicle_snapshot_saved = False
    if is_recorded_file:
        print(
            "Recorded file: plays once (no automatic loop). "
            "Timestamps on snapshots are real clock time while the file is processed."
        )
        if PER_PERSON_VIOLATION_TRACKING:
            print(
                "Per-person tracking: one snapshot per person until they leave the monitored zone "
                f"for {person_left_sec:g}s; same person can be reported again after they return.\n"
            )
            if ENABLE_SCENE_BREAK_RESET:
                print(
                    f"Scene break reset: vehicle dedup only (no person/vehicle for "
                    f"{SCENE_BREAK_NO_PERSON_SEC}s between clips). "
                    f"Max {SEGMENT_MAX_VEHICLE_VIOLATIONS} vehicle alert(s) per scene.\n"
                )
        elif ONE_PPE_SNAPSHOT_PER_VIDEO_FILE:
            print("Recorded file: at most one PPE violation snapshot per camera run.\n")

    import camera_policies as cam_policies

    def _load_camera_areas():
        if active_camera_id:
            return cam_policies.get_detection_areas(active_camera_id)
        return cam_policies.get_areas_for_location(active_location)

    camera_areas = _load_camera_areas()
    area_rules_reload_every = 30  # pick up Camera Setup changes without restarting detection
    has_vehicle_zones = any(
        (a.get("rule") or "").strip().lower() == "vehicle_detected"
        for a in (camera_areas or [])
    )

    if camera_areas:
        area_label = active_camera_id or active_location
        print(f"Area rules loaded for camera '{area_label}':")
        for area in camera_areas:
            rule = (area.get("rule") or "ppe").strip().lower()
            if rule == "person_detected":
                rule_label = "Person in restricted area (no PPE checks)"
            elif rule == "ppe":
                rule_label = "PPE (helmet, vest, mask, glasses)"
            elif rule == "vehicle_detected":
                rule_label = "Vehicle in zone (+ PPE on people in zone)"
            else:
                rule_label = rule
            print(f"  - {area.get('name', 'Area')}: {rule_label}")
    else:
        print(f"No area rules for '{active_location}' — using PPE detection on full frame.")

    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = capture.get(cv2.CAP_PROP_FPS)
    if width and height:
        print(f"Video properties: {width}x{height} @ {fps} FPS\n")
    else:
        print("Video properties: will show from first frame\n")

    frame_count = 0
    fps_start_time = time.time()
    fps_frame_count = 0
    run_control = {"stop": False}

    def _on_sigint(signum, frame):
        run_control["stop"] = True

    signal.signal(signal.SIGINT, _on_sigint)
    wait_ms = 30
    last_violation_save_time = 0
    last_person_scene_save_time = 0
    last_email_time = 0
    violation_save_cooldown_sec = 2  # Min seconds between saving violation images
    reported_persons = []  # [{"last_seen": ts, "box": (x1, y1, x2, y2), "confidence": conf}, ...]
    reported_vehicles = []  # [{"last_seen": ts, "box": (x1, y1, x2, y2), "confidence": conf}, ...]
    vehicle_presence_state = {
        "active": False,      # vehicle currently considered present in zone
        "reported": False,    # snapshot already saved for current continuous presence
        "last_seen": 0.0,
    }

    # Clip recording: rolling buffer (1 min before) + post queue (1 min after)
    clip_buffer = []
    clip_buffer_max = CLIP_PRE_SEC * CLIP_FPS
    last_clip_frame_time = 0
    clip_post_state = {"queue": None, "end_time": 0}  # shared with main loop and violation block
    helmet_history = deque(maxlen=max(1, int(HELMET_CONFIRM_WINDOW_FRAMES)))
    vest_history = deque(maxlen=max(1, int(VEST_CONFIRM_WINDOW_FRAMES)))
    mask_history = deque(maxlen=max(1, int(MASK_CONFIRM_WINDOW_FRAMES)))
    glasses_history = deque(maxlen=max(1, int(GLASSES_CONFIRM_WINDOW_FRAMES)))
    person_detected_history = deque(maxlen=max(1, int(HELMET_CONFIRM_WINDOW_FRAMES)))
    vehicle_detected_history = deque(maxlen=max(1, int(HELMET_CONFIRM_WINDOW_FRAMES)))
    prev_scene_signature = None
    scene_quiet_since = None  # no person AND no vehicle in zone (true clip gap)
    scene_segment_index = 1
    segment_vehicle_saves = 0
    segment_last_save_time = 0.0
    monitored_zone_empty_since = None
    monitored_zone_empty_frames = 0

    try:
        while not run_control["stop"]:
            ret, frame = capture.read()
            if not ret:
                print("End of video stream or failed to read frame.")
                break
            if run_control["stop"]:
                break
            loop_now = time.time()

            # Run inference
            results = model(frame, conf=CONFIDENCE_THRESHOLD)
            if run_control["stop"]:
                break
            has_boxes = len(results[0].boxes) > 0
            has_person = frame_has_person(results) if has_boxes else False
            fh, fw = frame.shape[:2]
            vehicle_in_zone_now = (
                frame_has_vehicle_in_areas(results, camera_areas, fw, fh)
                if has_boxes and has_vehicle_zones
                else False
            )

            persons_for_zone = get_person_detections(results) if has_boxes else []
            # Reset per-person memory only when nobody is visible in the frame (true "left").
            if has_person:
                monitored_zone_empty_since = None
                monitored_zone_empty_frames = 0
            else:
                monitored_zone_empty_frames += 1
                if monitored_zone_empty_since is None:
                    monitored_zone_empty_since = loop_now
                prev_count = len(reported_persons)
                if is_recorded_file:
                    empty_thresh = max(1, int((fps or 25.0) * person_left_sec))
                    if reported_persons and monitored_zone_empty_frames >= empty_thresh:
                        reported_persons = []
                        monitored_zone_empty_frames = 0
                        monitored_zone_empty_since = None
                        print(
                            f"No person in frame for {person_left_sec:g}s of video "
                            f"({empty_thresh} frames) — person can be reported again when someone returns."
                        )
                else:
                    reported_persons = clear_reported_persons_if_zone_empty(
                        reported_persons,
                        monitored_zone_empty_since,
                        person_left_sec,
                        loop_now,
                    )
                if (
                    not is_recorded_file
                    and prev_count
                    and not reported_persons
                ):
                    print(
                        f"No person in frame for {person_left_sec:g}s — "
                        "person can be reported again when someone returns."
                    )

            if is_recorded_file and ENABLE_SCENE_BREAK_RESET:
                scene_break = False
                scene_reason = ""
                # Only treat as a new clip when BOTH person and vehicle/machinery are gone.
                # A brief "no person" frame while the loader is still visible was resetting
                # vehicle dedup and causing repeat "Vehicle detected" alerts.
                scene_is_quiet = not has_person and not vehicle_in_zone_now
                if scene_is_quiet:
                    if scene_quiet_since is None:
                        scene_quiet_since = loop_now
                    elif (loop_now - scene_quiet_since) >= SCENE_BREAK_NO_PERSON_SEC:
                        scene_break = True
                        scene_reason = "gap"
                else:
                    scene_quiet_since = None

                curr_sig = _frame_scene_signature(frame)
                if ENABLE_SCENE_BREAK_VISUAL_RESET:
                    if (
                        prev_scene_signature is not None
                        and (reported_persons or segment_vehicle_saves > 0)
                        and _scene_histogram_similarity(prev_scene_signature, curr_sig)
                        < SCENE_BREAK_VISUAL_CORRELATION
                    ):
                        scene_break = True
                        scene_reason = "cut"
                prev_scene_signature = curr_sig

                if scene_break:
                    if CLEAR_REPORTED_PERSONS_ON_SCENE_BREAK:
                        reported_persons = []
                    reported_vehicles = []
                    vehicle_presence_state["active"] = False
                    vehicle_presence_state["reported"] = False
                    vehicle_presence_state["last_seen"] = 0.0
                    last_person_scene_save_time = 0
                    segment_vehicle_saves = 0
                    segment_last_save_time = 0.0
                    _clear_confirmation_histories(
                        helmet_history,
                        vest_history,
                        mask_history,
                        glasses_history,
                        person_detected_history,
                        vehicle_detected_history,
                    )
                    scene_segment_index += 1
                    print(
                        f"Scene break ({scene_reason}) — tracking reset for clip/segment "
                        f"#{scene_segment_index}"
                    )

            if not has_boxes:
                frame_count += 1
                continue

            if frame_count > 0 and frame_count % area_rules_reload_every == 0:
                camera_areas = _load_camera_areas()
                has_vehicle_zones = any(
                    (a.get("rule") or "").strip().lower() == "vehicle_detected"
                    for a in (camera_areas or [])
                )

            h, w = frame.shape[:2]
            vehicle_in_zone = vehicle_in_zone_now if has_vehicle_zones else False
            if vehicle_in_zone:
                vehicle_presence_state["last_seen"] = loop_now
                if not vehicle_presence_state["active"]:
                    vehicle_presence_state["active"] = True
                    vehicle_presence_state["reported"] = False
            else:
                if vehicle_presence_state["active"] and (
                    loop_now - vehicle_presence_state["last_seen"] >= VEHICLE_LEFT_FRAME_SEC
                ):
                    vehicle_presence_state["active"] = False
                    # Keep reported=True after a vehicle snapshot so detection flicker
                    # does not allow another save in the same scene.
                    if segment_vehicle_saves < SEGMENT_MAX_VEHICLE_VIOLATIONS:
                        vehicle_presence_state["reported"] = False
            if not has_person and not vehicle_in_zone:
                frame_count += 1
                continue

            has_detection = has_boxes
            frame_detections = extract_detections(results) if has_detection else []
            all_persons = get_person_detections(results) if has_detection else []

            primary_person = get_primary_person_detection(results) if has_person else None
            area_rule = (
                get_area_rule_for_person(primary_person["box"], camera_areas, w, h)
                if primary_person
                else "none"
            )
            if has_person and camera_areas and area_rule == "none":
                if not vehicle_in_zone:
                    continue  # Person is outside all configured zones — ignore frame

            person_detected = False
            vehicle_detected = False
            if vehicle_in_zone:
                vehicle_detected_history.append(True)
                vd_hits = sum(1 for x in vehicle_detected_history if x)
                vehicle_detected = vd_hits >= HELMET_CONFIRM_REQUIRED_FRAMES
            else:
                vehicle_detected_history.append(False)

            if not has_person:
                no_helmet = no_vest = no_glasses = no_mask = False
                runtime_notes = []
            elif area_rule == "person_detected":
                # Person-in-zone rule: any person in this area is the violation (no PPE checks).
                person_detected_history.append(True)
                pd_hits = sum(1 for x in person_detected_history if x)
                person_detected = pd_hits >= HELMET_CONFIRM_REQUIRED_FRAMES
                no_helmet = no_vest = no_glasses = no_mask = False
                runtime_notes = []
            else:
                person_detected_history.append(False)
                if camera_areas:
                    zone_persons = get_persons_for_area_rule(
                        all_persons, camera_areas, w, h, "ppe"
                    )
                else:
                    zone_persons = list(all_persons)
                if not zone_persons and all_persons:
                    zone_persons = list(all_persons)
                no_helmet, no_vest, no_glasses, no_mask, _zone_violators, runtime_notes = (
                    get_zone_ppe_violations(zone_persons, frame_detections, frame)
                )
                helmet_history.append(no_helmet)
                vest_history.append(no_vest)
                mask_history.append(no_mask)
                glasses_history.append(no_glasses)
                helmet_hits = sum(1 for x in helmet_history if x)
                vest_hits = sum(1 for x in vest_history if x)
                mask_hits = sum(1 for x in mask_history if x)
                glasses_hits = sum(1 for x in glasses_history if x)
                no_helmet = helmet_hits >= HELMET_CONFIRM_REQUIRED_FRAMES
                no_vest = vest_hits >= VEST_CONFIRM_REQUIRED_FRAMES
                no_mask = mask_hits >= MASK_CONFIRM_REQUIRED_FRAMES
                no_glasses = glasses_hits >= GLASSES_CONFIRM_REQUIRED_FRAMES
                runtime_notes = []

            has_violation = (
                vehicle_detected
                or person_detected
                or any([no_helmet, no_vest, no_glasses, no_mask])
            )

            annotated_frame = results[0].plot()
            snapshot_frame = annotated_frame.copy()
            now = time.time()
            # Feed clip buffer at CLIP_FPS (pre-violation)
            if now - last_clip_frame_time >= 1.0 / CLIP_FPS:
                clip_buffer.append(annotated_frame.copy())
                if len(clip_buffer) > clip_buffer_max:
                    clip_buffer.pop(0)
                last_clip_frame_time = now
            # Feed post-violation queue at CLIP_FPS if we're recording a clip
            if clip_post_state["queue"] is not None:
                if now < clip_post_state["end_time"]:
                    if now - clip_post_state.get("last_put", 0) >= 1.0 / CLIP_FPS:
                        try:
                            clip_post_state["queue"].put(annotated_frame.copy(), block=False)
                            clip_post_state["last_put"] = now
                        except queue.Full:
                            pass
                else:
                    try:
                        clip_post_state["queue"].put(None, block=False)
                    except queue.Full:
                        pass
                    clip_post_state["queue"] = None

            same_vehicle_still_in_frame = False
            person_violation = person_detected or any([no_helmet, no_vest, no_glasses, no_mask])
            if has_detection and all_persons:
                h, w = frame.shape[:2]
                reported_persons = refresh_reported_persons(
                    all_persons,
                    reported_persons,
                    w, h,
                    SAME_PERSON_THRESHOLD,
                    person_left_sec,
                )
                if vehicle_in_zone:
                    primary_vehicle = get_primary_vehicle_detection(results)
                    if primary_vehicle:
                        reported_vehicles, same_vehicle_still_in_frame = refresh_reported_and_check_same(
                            primary_vehicle,
                            reported_vehicles,
                            w, h,
                            SAME_VEHICLE_THRESHOLD,
                            VEHICLE_LEFT_FRAME_SEC,
                        )

            # Save violation only when: detection, cooldown passed, and not already reported while still in frame
            if has_detection and has_violation and (time.time() - last_violation_save_time) >= violation_save_cooldown_sec:
                h, w = frame.shape[:2]
                skip_person_save = False
                persons_to_register = []
                relevant_persons = []
                if (
                    is_recorded_file
                    and ONE_PPE_SNAPSHOT_PER_VIDEO_FILE
                    and file_ppe_snapshot_saved
                    and person_violation
                ):
                    skip_person_save = True
                if person_violation and all_persons and not skip_person_save:
                    if person_detected:
                        relevant_persons = get_persons_for_area_rule(
                            all_persons, camera_areas, w, h, "person_detected"
                        )
                    else:
                        relevant_persons = (
                            get_persons_for_area_rule(all_persons, camera_areas, w, h, "ppe")
                            if camera_areas
                            else list(all_persons)
                        )
                    if not relevant_persons:
                        relevant_persons = list(all_persons)
                    if PER_PERSON_VIOLATION_TRACKING:
                        unreported = get_unreported_persons(
                            relevant_persons,
                            reported_persons,
                            w, h,
                            SAME_PERSON_THRESHOLD,
                            person_left_sec,
                            NEW_PERSON_MIN_DISTANCE_FRAC,
                        )
                        if person_detected:
                            unreported_violators = list(unreported)
                        else:
                            unreported_violators = [
                                p for p in unreported
                                if person_has_ppe_violation(p, frame_detections, frame)
                            ]
                        if unreported_violators:
                            skip_person_save = False
                            persons_to_register = unreported_violators
                            save_nh = save_nv = save_ng = save_nm = False
                            for p in unreported_violators:
                                nh, nv, ng, nm, _ = get_violation_types_for_person(
                                    p, frame_detections, frame
                                )
                                save_nh = save_nh or nh
                                save_nv = save_nv or nv
                                save_ng = save_ng or ng
                                save_nm = save_nm or nm
                            no_helmet, no_vest, no_glasses, no_mask = (
                                save_nh, save_nv, save_ng, save_nm
                            )
                        else:
                            skip_person_save = True
                        if (
                            not skip_person_save
                            and not unreported_violators
                            and last_person_scene_save_time
                            and (time.time() - last_person_scene_save_time) < PERSON_SCENE_COOLDOWN_SEC
                        ):
                            skip_person_save = True
                    else:
                        genuinely_new = get_genuinely_unreported_persons(
                            relevant_persons,
                            reported_persons,
                            w, h,
                            SAME_PERSON_THRESHOLD,
                            person_left_sec,
                            NEW_PERSON_MIN_DISTANCE_FRAC,
                        )
                        any_tracked_in_zone = any(
                            _person_matches_tracked(
                                p, reported_persons, w, h,
                                SAME_PERSON_THRESHOLD, person_left_sec,
                            )
                            for p in relevant_persons
                        )
                        if genuinely_new:
                            skip_person_save = False
                            persons_to_register = list(relevant_persons)
                        elif any_tracked_in_zone:
                            skip_person_save = True
                        elif not reported_persons:
                            skip_person_save = False
                            persons_to_register = list(relevant_persons)
                        else:
                            skip_person_save = True
                        if (
                            not skip_person_save
                            and last_person_scene_save_time
                            and (time.time() - last_person_scene_save_time) < PERSON_SCENE_COOLDOWN_SEC
                            and (any_tracked_in_zone or reported_persons)
                        ):
                            skip_person_save = True
                elif person_violation:
                    skip_person_save = True

                vehicle_already_reported = vehicle_detected and vehicle_presence_state["reported"]
                vehicle_skip = vehicle_detected and (
                    vehicle_already_reported or same_vehicle_still_in_frame
                )
                if (
                    vehicle_detected
                    and SEGMENT_MAX_VEHICLE_VIOLATIONS > 0
                    and segment_vehicle_saves >= SEGMENT_MAX_VEHICLE_VIOLATIONS
                ):
                    vehicle_skip = True
                if (
                    is_recorded_file
                    and ONE_PPE_SNAPSHOT_PER_VIDEO_FILE
                    and file_vehicle_snapshot_saved
                    and vehicle_detected
                ):
                    vehicle_skip = True
                if vehicle_detected and not person_violation:
                    skip_save = vehicle_skip
                elif person_violation and not vehicle_detected:
                    skip_save = skip_person_save
                elif vehicle_detected and person_violation:
                    skip_save = vehicle_skip and skip_person_save
                else:
                    skip_save = False

                has_new_person_violator = bool(
                    PER_PERSON_VIOLATION_TRACKING and persons_to_register
                )
                if (
                    not skip_save
                    and segment_last_save_time
                    and (loop_now - segment_last_save_time) < SCENE_MIN_SECONDS_BETWEEN_SAVES
                    and not has_new_person_violator
                ):
                    skip_save = True

                if skip_save:
                    pass  # Same person/vehicle still in frame – don't report again until they leave
                else:
                    path, dt_str, basename, clip_basename = save_violation_image(
                        snapshot_frame,
                        no_helmet=no_helmet,
                        no_vest=no_vest,
                        no_glasses=no_glasses,
                        no_mask=no_mask,
                        person_detected=person_detected,
                        vehicle_detected=vehicle_detected,
                        location=active_location,
                        camera_id=active_camera_id or None,
                    )
                    if vehicle_detected:
                        vtype = VEHICLE_DETECTED_VIOLATION_LABEL
                    elif person_detected:
                        vtype = PERSON_DETECTED_VIOLATION_LABEL
                    else:
                        vtype = "PPE violation"
                    print(f"{vtype} saved: {basename} ({dt_str})")
                    if persons_to_register:
                        print(f"  New person track(s) this snapshot: {len(persons_to_register)}")
                    last_violation_save_time = time.time()
                    segment_last_save_time = loop_now
                    if person_violation:
                        last_person_scene_save_time = time.time()
                        if is_recorded_file and ONE_PPE_SNAPSHOT_PER_VIDEO_FILE:
                            file_ppe_snapshot_saved = True
                    if vehicle_detected:
                        segment_vehicle_saves += 1
                        if is_recorded_file and ONE_PPE_SNAPSHOT_PER_VIDEO_FILE:
                            file_vehicle_snapshot_saved = True
                        vehicle_presence_state["reported"] = True
                        primary_vehicle = get_primary_vehicle_detection(results)
                        if primary_vehicle:
                            reported_vehicles.append({
                                "last_seen": time.time(),
                                "box": primary_vehicle["box"],
                                "confidence": primary_vehicle["confidence"],
                            })
                    if person_detected and relevant_persons:
                        mark_reported = list(relevant_persons)
                    else:
                        mark_reported = expand_persons_near_anchors(
                            persons_to_register,
                            relevant_persons or all_persons,
                            w, h,
                            SAME_PERSON_THRESHOLD,
                        )
                    if mark_reported:
                        register_reported_persons(
                            mark_reported,
                            reported_persons,
                            w, h,
                            SAME_PERSON_THRESHOLD,
                            person_left_sec,
                        )
                    # Start clip recording (1 min before + 1 min after) if not already recording
                    if clip_post_state["queue"] is None and len(clip_buffer) > 0:
                        import violations_log as vlog
                        pre_frames = list(clip_buffer)
                        clip_path = os.path.join(vlog.VIOLATIONS_DIR, clip_basename)
                        os.makedirs(vlog.VIOLATIONS_DIR, exist_ok=True)
                        post_q = queue.Queue(maxsize=0)  # unbounded so we don't drop frames
                        clip_post_state["queue"] = post_q
                        clip_post_state["end_time"] = time.time() + CLIP_POST_SEC
                        clip_post_state["last_put"] = time.time()
                        h, w = annotated_frame.shape[:2]
                        t = threading.Thread(
                            target=_write_clip_thread,
                            args=(pre_frames, clip_path, post_q, w, h, CLIP_FPS, CLIP_POST_SEC, basename, clip_basename),
                            daemon=True,
                        )
                        t.start()
                    # Email alert (non-blocking) when configured; use cooldown to avoid spam
                    try:
                        import email_alert
                        if (
                            ENABLE_EMAIL_ALERTS
                            and email_alert.is_email_configured()
                            and email_alert.camera_sends_email_alerts(
                                active_camera_id, active_camera_name
                            )
                            and (time.time() - last_email_time) >= EMAIL_COOLDOWN_SEC
                        ):
                            tags = []
                            if vehicle_detected:
                                tags.append(VEHICLE_DETECTED_VIOLATION_LABEL)
                            if person_detected:
                                tags.append(PERSON_DETECTED_VIOLATION_LABEL)
                            if no_helmet:
                                tags.append("No Helmet")
                            if no_vest:
                                tags.append("No Vest")
                            if no_glasses:
                                tags.append("No Glasses")
                            if no_mask:
                                tags.append("No Mask")
                            email_primary = (
                                get_primary_person_detection(results)
                                if has_person
                                else None
                            )
                            email_areas = format_violation_area_names(
                                camera_areas,
                                w,
                                h,
                                results,
                                email_primary,
                                vehicle_detected=vehicle_detected,
                                person_detected=person_detected,
                                ppe_violation=any(
                                    [no_helmet, no_vest, no_glasses, no_mask]
                                ),
                            )
                            email_alert.send_email_in_background(
                                path,
                                violation_tags=tags or ["Violation"],
                                location=active_location,
                                datetime_str=dt_str,
                                camera_name=active_camera_name,
                                camera_id=active_camera_id or None,
                                area_names=email_areas,
                                image_basename=basename,
                            )
                            last_email_time = time.time()
                    except Exception as email_exc:
                        print(f"Email alert error: {email_exc}")

            # Calculate and display FPS
            fps_frame_count += 1
            if fps_frame_count % 30 == 0:
                elapsed = time.time() - fps_start_time
                fps = 30 / elapsed if elapsed > 0 else 0
                print(f"Processing at {fps:.1f} FPS (Frame {frame_count})")
                fps_start_time = time.time()

            if gui_available:
                # Draw quit hint on frame (top-left)
                cv2.putText(annotated_frame, "Press Q or Esc to quit", (10, 30),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                display_frame = annotated_frame
                screen_size = _get_screen_size()
                if screen_size:
                    screen_w, screen_h = screen_size
                    # Keep margins so taskbar/title bar do not crop the video.
                    display_frame = _resize_for_display(
                        annotated_frame,
                        max_w=max(320, screen_w - 120),
                        max_h=max(240, screen_h - 180),
                    )
                cv2.imshow("PPE Detection System", display_frame)
                key = cv2.waitKey(wait_ms)
                if key != -1:
                    key = key & 0xFF
                    if key == ord("q") or key == ord("Q") or key == 27:  # 27 = Esc
                        print("Quit key pressed. Stopping...")
                        run_control["stop"] = True
                        break
            else:
                filename = save_frame(annotated_frame, frame_count)
                if frame_count % 30 == 0:
                    print(f"Saved frame {frame_count} to {filename}. Press Ctrl+C to stop.")
                time.sleep(0.033)

            frame_count += 1

    except KeyboardInterrupt:
        run_control["stop"] = True
        print("\nInterrupted by user (Ctrl+C).")

    try:
        capture.release()
    except Exception:
        pass
    if gui_available:
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass

    print(f"\nProcessing complete. Processed {frame_count} frames.")
    if not gui_available:
        print(f"All frames saved to 'output_frames' directory.")
    return True

if __name__ == "__main__":
    ok = main()
    sys.exit(0 if ok is not False else 1)
