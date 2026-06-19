"""Extract and classify YOLO detections (person, vehicle, etc.)."""
from config.settings import PERSON_MIN_CONFIDENCE, REPORTED_PERSON_DUPLICATE_IOU_THRESHOLD
from detection.constants import PERSON_CLASS_KEYWORDS, VEHICLE_CLASS_KEYWORDS
from detection.geometry import _box_area, _box_iou, _normalize_label, _person_center_in_bounds
from detection.polygons import box_center_in_polygons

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

def frame_has_person(results):
    """Return True only if at least one detection is a person/human. Ignore frames with only machinery, cones, etc."""
    for detection in extract_detections(results):
        if detection["confidence"] < PERSON_MIN_CONFIDENCE:
            continue
        if any(kw in detection["label"] for kw in PERSON_CLASS_KEYWORDS):
            return True
    return False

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

def get_primary_person_detection(results):
    """Return the most stable person box for duplicate suppression."""
    persons = get_person_detections(results)
    return persons[0] if persons else None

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
            polygons = area.get("detection_areas") or []
            if polygons:
                if box_center_in_polygons(box, polygons, frame_w, frame_h):
                    return True
            else:
                bounds = area.get("bounds") or [0, 0, 1, 1]
                if _person_center_in_bounds(box, bounds, frame_w, frame_h):
                    return True
    return False

