"""Camera zone / area rules from Camera Setup."""
from detection.detections import get_vehicle_detections
from detection.geometry import _normalized_zone_area, _person_center_in_bounds
from detection.polygons import box_center_in_polygons


def _box_in_area(box, area, frame_w, frame_h):
    """True when box center is inside the area polygons or legacy bounds."""
    polygons = area.get("detection_areas") or []
    if polygons:
        return box_center_in_polygons(box, polygons, frame_w, frame_h)
    bounds = area.get("bounds") or [0, 0, 1, 1]
    return _person_center_in_bounds(box, bounds, frame_w, frame_h)


def _polygon_area_fraction(poly):
    pts = poly.get("points") or []
    if len(pts) < 3:
        return 1.0
    xs = [p.get("x", 0) for p in pts]
    ys = [p.get("y", 0) for p in pts]
    w = max(xs) - min(xs)
    h = max(ys) - min(ys)
    return max(0.0001, (w * h) / 10000.0)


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


def get_area_names_for_box(box, areas, frame_w, frame_h, rules=None):
    """Return area / polygon names containing the center of the given box."""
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
        polygons = area.get("detection_areas") or []
        if polygons:
            for poly in polygons:
                if box_center_in_polygons(box, [poly], frame_w, frame_h):
                    n = (poly.get("name") or area.get("name") or "Area").strip() or "Area"
                    if n not in names:
                        names.append(n)
        elif _box_in_area(box, area, frame_w, frame_h):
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


def get_enabled_rules_from_areas(areas):
    """Union of enabled violation rule ids configured for this camera."""
    if not areas:
        return {"ppe"}
    enabled = set()
    for area in areas:
        rules = area.get("rules")
        if rules:
            for r in rules:
                rid = (r or "").strip().lower()
                if rid:
                    enabled.add(rid)
        else:
            enabled.add((area.get("rule") or "ppe").strip().lower())
    return enabled or {"ppe"}


def person_in_detection_roi(person_box, areas, frame_w, frame_h):
    """True when person center lies inside any saved detection polygon or legacy bounds."""
    if not areas or person_box is None:
        return True
    for area in areas:
        if _box_in_area(person_box, area, frame_w, frame_h):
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


def get_area_rule_for_person(person_box, areas, frame_w, frame_h):
    """
    Decide which rule applies to a person based on camera setup zones.
    When multiple polygons/zones overlap, the smallest containing area wins.
    """
    if not areas:
        return "ppe"
    matches = []
    for area in areas:
        rule = (area.get("rule") or "ppe").strip().lower()
        if rule not in ("ppe", "person_detected", "vehicle_detected", "person_out_of_lane"):
            continue
        polygons = area.get("detection_areas") or []
        if polygons:
            for poly in polygons:
                if box_center_in_polygons(person_box, [poly], frame_w, frame_h):
                    matches.append((rule, _polygon_area_fraction(poly)))
        elif _box_in_area(person_box, area, frame_w, frame_h):
            bounds = area.get("bounds") or [0, 0, 1, 1]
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


def filter_boxes_in_detection_areas(boxes, areas, frame_w, frame_h):
    """Keep detections whose center lies inside any configured detection polygon."""
    if not areas:
        return list(boxes or [])
    kept = []
    for item in boxes or []:
        box = item.get("box") if isinstance(item, dict) else item
        if any(_box_in_area(box, area, frame_w, frame_h) for area in areas):
            kept.append(item)
    return kept
