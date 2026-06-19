"""Point-in-polygon checks for detection areas."""
import cv2
import numpy as np

from detection_areas import is_full_frame_areas, union_bounds_normalized


def _polygon_points_array(points):
    return np.array(
        [[float(p.get("x", 0)), float(p.get("y", 0))] for p in (points or [])],
        dtype=np.float32,
    )


def point_in_polygon_pct(px, py, points):
    """True when (px, py) in 0–100 space lies inside the polygon."""
    if not points or len(points) < 3:
        return True
    pts = _polygon_points_array(points)
    if pts.shape[0] < 3:
        return True
    return cv2.pointPolygonTest(pts, (float(px), float(py)), False) >= 0


def adjust_box_to_full_frame(box, crop_meta):
    if not crop_meta or box is None:
        return box
    x0 = crop_meta.get("x0", 0)
    y0 = crop_meta.get("y0", 0)
    return (box[0] + x0, box[1] + y0, box[2] + x0, box[3] + y0)


def detection_frame_metrics(crop_meta, detect_frame):
    if crop_meta:
        return crop_meta["full_w"], crop_meta["full_h"]
    h, w = detect_frame.shape[:2]
    return w, h


def box_center_in_polygons(box, polygons, frame_w, frame_h):
    """True when box center lies inside any detection-area polygon."""
    if frame_w <= 0 or frame_h <= 0:
        return False
    if not polygons:
        return True
    x1, y1, x2, y2 = box
    cx = ((x1 + x2) / 2.0) / frame_w * 100.0
    cy = ((y1 + y2) / 2.0) / frame_h * 100.0
    for poly in polygons:
        if point_in_polygon_pct(cx, cy, poly.get("points")):
            return True
    return False


def person_in_detection_polygons(person, polygons, frame_w, frame_h, crop_meta=None):
    box = adjust_box_to_full_frame(person.get("box"), crop_meta)
    return box_center_in_polygons(box, polygons, frame_w, frame_h)


def get_polygons_from_camera_areas(camera_areas):
    """Flatten detection_areas from the camera's zone assignment."""
    if not camera_areas:
        return []
    merged = []
    for area in camera_areas:
        for poly in area.get("detection_areas") or []:
            if (poly.get("points") or []) and len(poly.get("points")) >= 3:
                merged.append(poly)
    return merged


def get_crop_bounds_from_camera_areas(camera_areas):
    """
    Union bounding box for optional frame crop before YOLO.
    Returns normalized [x1,y1,x2,y2] or None for full frame.
    """
    polygons = get_polygons_from_camera_areas(camera_areas)
    if not polygons or is_full_frame_areas(polygons):
        return None
    return union_bounds_normalized(polygons)
