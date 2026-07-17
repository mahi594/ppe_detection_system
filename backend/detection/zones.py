"""Camera zone / area rules from Camera Setup."""
from detection.detections import get_vehicle_detections
from detection.geometry import _person_center_in_bounds
from detection.polygons import box_center_in_polygons


def _polygon_rules(poly, parent_area=None):
    """Enabled rule ids for a detection polygon (falls back to parent area rules)."""
    rules = poly.get("rules") if poly else None
    if rules:
        return {r.strip().lower() for r in rules if (r or "").strip()}
    if parent_area:
        parent_rules = parent_area.get("rules")
        if parent_rules:
            return {r.strip().lower() for r in parent_rules if (r or "").strip()}
        legacy = (parent_area.get("rule") or "ppe").strip().lower()
        return {legacy} if legacy else {"ppe"}
    return {"ppe"}


def _iter_polygons(camera_areas):
    """Yield (polygon, parent_area) for each saved detection polygon."""
    if not camera_areas:
        return
    for area in camera_areas:
        polygons = area.get("detection_areas") or []
        if polygons:
            for poly in polygons:
                if (poly.get("points") or []) and len(poly.get("points")) >= 3:
                    yield poly, area
        else:
            yield None, area


def _box_in_area(box, area, frame_w, frame_h):
    """True when box center is inside the area polygons or legacy bounds."""
    polygons = area.get("detection_areas") or []
    if polygons:
        return box_center_in_polygons(box, polygons, frame_w, frame_h)
    bounds = area.get("bounds") or [0, 0, 1, 1]
    return _person_center_in_bounds(box, bounds, frame_w, frame_h)


def get_polygon_for_box(box, camera_areas, frame_w, frame_h):
    """Return (polygon, parent_area) containing the box center, or (None, None)."""
    if box is None or not camera_areas:
        return None, None
    for poly, area in _iter_polygons(camera_areas):
        if poly is None:
            if _box_in_area(box, area, frame_w, frame_h):
                return None, area
            continue
        if box_center_in_polygons(box, [poly], frame_w, frame_h):
            return poly, area
    return None, None


def _rules_match_requested(rules, requested):
    requested = {r.strip().lower() for r in requested if (r or "").strip()}
    if not requested:
        return True
    if "ppe" in requested:
        return bool(rules & {"ppe", "no_helmet", "no_vest", "no_glasses", "no_mask", "no_gloves"})
    return bool(rules & requested)


def box_matches_rule(box, camera_areas, frame_w, frame_h, rule_id):
    """True when box center lies in a polygon/area that enables rule_id."""
    rid = (rule_id or "").strip().lower()
    if not rid:
        return False
    if not camera_areas:
        return True
    poly, area = get_polygon_for_box(box, camera_areas, frame_w, frame_h)
    if poly is not None:
        return _rules_match_requested(_polygon_rules(poly, area), {rid})
    if area is not None:
        return _rules_match_requested(_polygon_rules(None, area), {rid})
    return False


def get_area_names_for_box(box, areas, frame_w, frame_h, rules=None):
    """Return area / polygon names containing the center of the given box."""
    if not areas or box is None:
        return []
    rules_set = None
    if rules is not None:
        rules_set = {r.strip().lower() for r in rules}
    names = []
    for poly, area in _iter_polygons(areas):
        if poly is not None:
            poly_rules = _polygon_rules(poly, area)
            if rules_set is not None and not _rules_match_requested(poly_rules, rules_set):
                continue
            if box_center_in_polygons(box, [poly], frame_w, frame_h):
                n = (poly.get("name") or area.get("name") or "Area").strip() or "Area"
                if n not in names:
                    names.append(n)
        elif _box_in_area(box, area, frame_w, frame_h):
            area_rules = _polygon_rules(None, area)
            if rules_set is not None and not _rules_match_requested(area_rules, rules_set):
                continue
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
        for poly, area in _iter_polygons(camera_areas):
            if "vehicle_detected" in _polygon_rules(poly, area):
                n = (
                    (poly.get("name") if poly else None)
                    or area.get("name")
                    or "Area"
                ).strip() or "Area"
                if n not in names:
                    names.append(n)
    return ", ".join(names) if names else "Not specified"


def get_enabled_rules_from_areas(areas):
    """Union of enabled violation rule ids configured for this camera."""
    if not areas:
        return {"ppe"}
    enabled = set()
    for poly, area in _iter_polygons(areas):
        enabled.update(_polygon_rules(poly, area))
    return enabled or {"ppe"}


def person_in_detection_roi(person_box, areas, frame_w, frame_h):
    """True when person center lies inside any saved detection polygon or legacy bounds."""
    if not areas or person_box is None:
        return True
    for poly, area in _iter_polygons(areas):
        if poly is not None:
            if box_center_in_polygons(person_box, [poly], frame_w, frame_h):
                return True
        elif _box_in_area(person_box, area, frame_w, frame_h):
            return True
    return False


def get_monitored_zone_persons(person_detections, areas, frame_w, frame_h):
    """Persons inside the camera's saved detection frame area (ROI polygons)."""
    persons = list(person_detections or [])
    if not persons:
        return []
    if not areas:
        return persons
    return [p for p in persons if person_in_detection_roi(p["box"], areas, frame_w, frame_h)]


def get_persons_for_rule(person_detections, areas, frame_w, frame_h, rule_id):
    """Persons inside polygons that enable the given rule."""
    persons = list(person_detections or [])
    if not persons:
        return []
    if not areas:
        return persons
    rid = (rule_id or "").strip().lower()
    return [
        p for p in persons
        if box_matches_rule(p["box"], areas, frame_w, frame_h, rid)
    ]
