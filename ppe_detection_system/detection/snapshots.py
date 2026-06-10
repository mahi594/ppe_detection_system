"""Save violation snapshot images and register them in the DB."""
import os
import re
import uuid
from datetime import datetime

import cv2

from config.settings import LOCATION_NAME
from detection.constants import (
    PERSON_DETECTED_VIOLATION_LABEL,
    VEHICLE_DETECTED_VIOLATION_LABEL,
)
from paths import VIOLATIONS_DIR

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
    camera_name=None,
    zone_name=None,
    area_rule=None,
):
    """Save violation snapshot with date/time; return (full_path, datetime_str, image_basename)."""
    from services import violations_log as vlog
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
    from services import violations_log as vlog

    summary = (
        VEHICLE_DETECTED_VIOLATION_LABEL
        if vehicle_detected
        else vlog.build_violation_summary(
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
        vehicle_detected=vehicle_detected,
        location=active_loc,
        camera_id=camera_id,
        camera_name=camera_name,
        zone_name=zone_name,
        area_rule=area_rule,
        clip=clip_basename,
        image_path=filename,
        violation_summary=summary,
    )
    return filename, date_time_str, basename, clip_basename

