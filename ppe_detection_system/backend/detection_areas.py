"""Shared detection-area polygon normalization (web config + detection)."""
import logging
import uuid

from bounds import normalize_bounds

log = logging.getLogger(__name__)


def bounds_to_polygon_pct(bounds):
    """Convert normalized rectangle bounds to four corner points (0–100 %)."""
    b = normalize_bounds(bounds)
    return [
        {"x": round(b[0] * 100), "y": round(b[1] * 100)},
        {"x": round(b[2] * 100), "y": round(b[1] * 100)},
        {"x": round(b[2] * 100), "y": round(b[3] * 100)},
        {"x": round(b[0] * 100), "y": round(b[3] * 100)},
    ]


def normalize_point(point):
    p = point or {}
    return {
        "x": max(0, min(100, round(float(p.get("x", 0))))),
        "y": max(0, min(100, round(float(p.get("y", 0))))),
    }


def normalize_detection_area(area, index=0):
    if not area:
        return None
    aid = (area.get("id") or f"area_{uuid.uuid4().hex[:8]}").strip()
    name = (area.get("name") or f"Area {index + 1}").strip() or f"Area {index + 1}"
    points = [
        normalize_point(p)
        for p in (area.get("points") or [])
        if p is not None
    ]
    if len(points) < 3:
        return None
    return {"id": aid, "name": name, "points": points}


def normalize_detection_areas(areas=None, bounds=None):
    """Return validated polygon list; fall back to bounds rectangle when empty."""
    result = []
    for i, area in enumerate(areas or []):
        norm = normalize_detection_area(area, i)
        if norm:
            result.append(norm)
    if not result and bounds is not None:
        result.append({
            "id": "area_default",
            "name": "Area 1",
            "points": bounds_to_polygon_pct(bounds),
        })
    return result


def union_bounds_pct(areas):
    """Axis-aligned bounding box covering all polygon points (0–100 %)."""
    if not areas:
        return [0, 0, 100, 100]
    xs = []
    ys = []
    for area in areas:
        for pt in area.get("points") or []:
            xs.append(pt.get("x", 0))
            ys.append(pt.get("y", 0))
    if not xs:
        return [0, 0, 100, 100]
    return [min(xs), min(ys), max(xs), max(ys)]


def union_bounds_normalized(areas):
    bb = union_bounds_pct(areas)
    return [bb[0] / 100.0, bb[1] / 100.0, bb[2] / 100.0, bb[3] / 100.0]


def is_full_frame_areas(areas, tol=1):
    """True when polygons cover (almost) the entire frame."""
    if not areas:
        return True
    x1, y1, x2, y2 = union_bounds_pct(areas)
    return x1 <= tol and y1 <= tol and x2 >= (100 - tol) and y2 >= (100 - tol)


def infer_zones_saved(assign):
    """True when assignment stores user-drawn polygons (not just migrated bounds)."""
    if not assign:
        return False
    if assign.get("zones_saved"):
        return True
    raw = assign.get("detection_areas")
    if not isinstance(raw, list) or not raw:
        return False
    areas = normalize_detection_areas(raw, bounds=None)
    if len(areas) > 1:
        return True
    if len(areas) == 1:
        aid = (areas[0].get("id") or "").strip()
        if aid == "area_default":
            return False
        if not is_full_frame_areas(areas):
            return True
    return False


def stored_detection_areas(assign):
    """Polygons saved by the user in Camera Setup (empty when only defaults exist)."""
    if not infer_zones_saved(assign):
        return []
    return normalize_detection_areas(assign.get("detection_areas") or [], bounds=None)


def runtime_detection_areas(assign):
    """Polygons used for live detection (falls back to bounds rectangle)."""
    norm = assignment_from_storage(assign)
    return norm.get("detection_areas") or []


def assignment_from_storage(assign):
    """Normalize camera zone assignment with detection_areas + derived bounds."""
    rule = (assign.get("rule") or "ppe").strip() or "ppe"
    bounds = normalize_bounds(assign.get("bounds"))
    raw_areas = assign.get("detection_areas")
    if raw_areas is not None:
        areas = normalize_detection_areas(raw_areas, bounds=None)
    else:
        areas = normalize_detection_areas(None, bounds=bounds)
    if areas:
        bounds = union_bounds_normalized(areas)
    return {
        "camera_id": (assign.get("camera_id") or "").strip(),
        "rule": rule,
        "detection_areas": areas,
        "bounds": bounds,
    }
