"""Shared detection-area polygon normalization (web config + detection)."""
import logging
import uuid

from bounds import normalize_bounds

log = logging.getLogger(__name__)

SELECTABLE_POLYGON_RULES = frozenset({"ppe", "no_helmet", "no_vest", "no_glasses", "no_mask", "no_gloves", "person_detected", "vehicle_detected"})


def normalize_polygon_rules(rules=None, rule=None, default_rules=None):
    """Return ordered list of enabled violation rule ids for a detection polygon."""
    out = []
    if rules is not None:
        for r in rules:
            rid = (r or "").strip().lower()
            if rid in SELECTABLE_POLYGON_RULES and rid not in out:
                out.append(rid)
    if not out and rule:
        legacy = (rule or "").strip().lower()
        if legacy in SELECTABLE_POLYGON_RULES:
            out = [legacy]
    if not out and default_rules:
        for r in default_rules:
            rid = (r or "").strip().lower()
            if rid in SELECTABLE_POLYGON_RULES and rid not in out:
                out.append(rid)
    return out or ["ppe"]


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


def normalize_detection_area(area, index=0, default_rules=None):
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
    rules = normalize_polygon_rules(
        area.get("rules"),
        area.get("rule"),
        default_rules,
    )
    return {"id": aid, "name": name, "points": points, "rules": rules}


def normalize_detection_areas(areas=None, bounds=None, default_rules=None):
    """Return validated polygon list; fall back to bounds rectangle when empty."""
    result = []
    for i, area in enumerate(areas or []):
        norm = normalize_detection_area(area, i, default_rules=default_rules)
        if norm:
            result.append(norm)
    if not result and bounds is not None:
        result.append({
            "id": "area_default",
            "name": "Area 1",
            "points": bounds_to_polygon_pct(bounds),
            "rules": normalize_polygon_rules(None, None, default_rules),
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
    rule = (assign.get("rule") or "ppe").strip() or "ppe"
    camera_rules = normalize_polygon_rules(assign.get("rules"), rule, None)
    return normalize_detection_areas(
        assign.get("detection_areas") or [],
        bounds=None,
        default_rules=camera_rules,
    )


def runtime_detection_areas(assign):
    """Polygons used for live detection (falls back to bounds rectangle)."""
    norm = assignment_from_storage(assign)
    return norm.get("detection_areas") or []


def assignment_from_storage(assign):
    """Normalize camera zone assignment with detection_areas + derived bounds."""
    rule = (assign.get("rule") or "ppe").strip() or "ppe"
    camera_rules = normalize_polygon_rules(assign.get("rules"), rule, None)
    bounds = normalize_bounds(assign.get("bounds"))
    raw_areas = assign.get("detection_areas")
    if raw_areas is not None:
        areas = normalize_detection_areas(raw_areas, bounds=None, default_rules=camera_rules)
    else:
        areas = normalize_detection_areas(None, bounds=bounds, default_rules=camera_rules)
    if areas:
        bounds = union_bounds_normalized(areas)
    return {
        "camera_id": (assign.get("camera_id") or "").strip(),
        "rule": rule,
        "detection_areas": areas,
        "bounds": bounds,
    }
