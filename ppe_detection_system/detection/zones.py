"""Camera zone / area rules from Camera Setup."""
from detection.detections import get_vehicle_detections
from detection.geometry import _normalized_zone_area, _person_center_in_bounds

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

