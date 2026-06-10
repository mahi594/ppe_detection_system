"""Bounding-box geometry helpers shared across detection modules."""
from bounds import normalize_bounds
from config.settings import HARDHAT_HEAD_REGION_RATIO


def _normalize_label(label):
    return (label or "").strip().lower()

def _box_center(box):
    x1, y1, x2, y2 = box
    return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)

def _center_distance(box_a, box_b): #Straight-line distance between two box centers.
    ax, ay = _box_center(box_a)
    bx, by = _box_center(box_b)
    return ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5

def _face_region_for_person(person_box):
    """Upper face region for mask/glasses checks."""
    x1, y1, x2, y2 = person_box
    height = max(1.0, y2 - y1)
    return (x1 + (x2 - x1) * 0.15, y1 + height * 0.08, x2 - (x2 - x1) * 0.15, y1 + height * 0.42)

def _box_area(box):  #calculate the box area
    x1, y1, x2, y2 = box
    return max(0.0, float(x2 - x1)) * max(0.0, float(y2 - y1))

def _detection_overlaps_region(detection_box, region, min_frac=0.25):
    inter = _intersection_area(detection_box, region)
    det_area = _box_area(detection_box)
    if det_area <= 0:
        return False
    return (inter / det_area) >= min_frac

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

def _normalized_zone_area(bounds):
    """Area of a zone in normalized 0–1 coordinates."""
    bx1, by1, bx2, by2 = [float(b) for b in (bounds or [0, 0, 1, 1])[:4]]
    return max(0.0, bx2 - bx1) * max(0.0, by2 - by1)

def _box_iou(box_a, box_b): #How much two boxes overlap (0 = none, 1 = same box).
    inter = _intersection_area(box_a, box_b)
    if inter <= 0:
        return 0.0
    union = _box_area(box_a) + _box_area(box_b) - inter
    if union <= 0:
        return 0.0
    return inter / union

def _person_center_in_bounds(person_box, bounds, frame_w, frame_h):
    """Check if a person's center lies inside normalized area bounds [x1, y1, x2, y2]."""
    if frame_w <= 0 or frame_h <= 0:
        return False
    x1, y1, x2, y2 = person_box
    cx = ((x1 + x2) / 2.0) / frame_w
    cy = ((y1 + y2) / 2.0) / frame_h
    bx1, by1, bx2, by2 = normalize_bounds(bounds)
    return bx1 <= cx <= bx2 and by1 <= cy <= by2

def _torso_region_for_person(person_box):
    """Middle body region for vest checks."""
    x1, y1, x2, y2 = person_box
    height = max(1.0, y2 - y1)
    return (x1, y1 + height * 0.2, x2, y1 + height * 0.85)

