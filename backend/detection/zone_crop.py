"""Crop video frames to the active Camera Setup zone before detection (zoom-to-zone)."""

from bounds import normalize_bounds
from detection.polygons import get_crop_bounds_from_camera_areas
from detection_areas import is_full_frame_areas


def is_full_frame(bounds, tol=0.01):
    """True when bounds cover (almost) the entire frame — no crop needed."""
    b = normalize_bounds(bounds)
    return b[0] <= tol and b[1] <= tol and b[2] >= (1.0 - tol) and b[3] >= (1.0 - tol)


def get_zone_crop_bounds(camera_areas):
    """
    Return normalized [x1, y1, x2, y2] to crop to before YOLO, or None for full frame.
    Uses union bbox of all detection-area polygons on the camera.
    """
    crop = get_crop_bounds_from_camera_areas(camera_areas)
    if crop is not None:
        return crop
    if not camera_areas:
        return None
    bounds = normalize_bounds(camera_areas[0].get("bounds"))
    polygons = camera_areas[0].get("detection_areas") or []
    if polygons and is_full_frame_areas(polygons):
        return None
    if is_full_frame(bounds):
        return None
    return bounds


def pixel_crop_rect(bounds, frame_w, frame_h):
    """Convert normalized bounds to pixel coordinates (x1, y1, x2, y2)."""
    bx1, by1, bx2, by2 = normalize_bounds(bounds)
    x1 = max(0, min(frame_w - 1, int(bx1 * frame_w)))
    y1 = max(0, min(frame_h - 1, int(by1 * frame_h)))
    x2 = max(x1 + 1, min(frame_w, int(round(bx2 * frame_w))))
    y2 = max(y1 + 1, min(frame_h, int(round(by2 * frame_h))))
    return x1, y1, x2, y2


def apply_zone_crop(frame, bounds):
    """
    Crop frame to bounds. Returns (cropped_frame, crop_meta).
    crop_meta is None when bounds is None (full frame).
    """
    if bounds is None:
        return frame, None
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = pixel_crop_rect(bounds, w, h)
    cropped = frame[y1:y2, x1:x2].copy()
    return cropped, {
        "x0": x1,
        "y0": y1,
        "crop_w": x2 - x1,
        "crop_h": y2 - y1,
        "full_w": w,
        "full_h": h,
    }


def format_bounds_percent(bounds):
    b = normalize_bounds(bounds)
    return (
        f"x1={b[0]*100:.0f}% y1={b[1]*100:.0f}% "
        f"x2={b[2]*100:.0f}% y2={b[3]*100:.0f}%"
    )
