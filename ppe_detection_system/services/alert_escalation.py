"""Hierarchical violation email escalation to User Assignment recipients."""
from __future__ import annotations

import threading
import time

from services.alert_recipients import recipients_for_violation


def _delay_sec():
    try:
        from config.settings import ALERT_ESCALATION_DELAY_SEC
        return max(0, int(ALERT_ESCALATION_DELAY_SEC))
    except Exception:
        return 7200


def _format_wait(delay_sec):
    if delay_sec >= 3600 and delay_sec % 3600 == 0:
        hours = delay_sec // 3600
        return f"{hours} hour(s)"
    mins = max(1, delay_sec // 60) if delay_sec else 0
    return f"{mins} minute(s)"


def _escalation_note(level, delay_sec):
    if level == 1:
        return (
            "Immediate — first alert in the escalation chain "
            "(Level 1: Camera Supervisor)."
        )
    if level == 2:
        return (
            f"Sent {_format_wait(delay_sec)} after the initial camera-level alert "
            "(Level 2: Zone Supervisor)."
        )
    return (
        f"Sent {_format_wait(delay_sec * 2)} after the initial alert "
        "(Level 3: Location Manager — final escalation step)."
    )


def _send_one(person, payload, level, delay_sec):
    from services import email_alert

    wait_sec = max(0, (level - 1) * delay_sec)
    if wait_sec:
        time.sleep(wait_sec)

    role_label = person.get("role_label") or "Supervisor"
    note = _escalation_note(level, delay_sec)
    ok = email_alert.send_email_alert(
        image_path=payload.get("image_path"),
        violation_tags=payload.get("violation_tags"),
        location=payload.get("location"),
        datetime_str=payload.get("datetime_str"),
        camera_name=payload.get("camera_name"),
        camera_id=payload.get("camera_id"),
        area_names=payload.get("area_names"),
        image_basename=payload.get("image_basename"),
        attachment_bytes=payload.get("attachment_bytes"),
        attachment_filename=payload.get("attachment_filename"),
        to_email=person.get("email"),
        recipient_name=person.get("name"),
        alert_level=level,
        recipient_role_label=role_label,
        escalation_note=note,
    )
    if ok:
        print(
            f"Violation alert Level {level} -> {role_label}: "
            f"{person.get('email')} "
            f"({payload.get('camera_name') or payload.get('camera_id') or 'camera'})"
            + (f" [after {_format_wait(wait_sec)}]" if wait_sec else " [immediate]")
        )
    return ok


def _fallback_receiver(payload):
    from services import email_alert

    print(
        "No User Assignment recipients for this camera — "
        "sending fallback alert to RECEIVER_EMAIL in .env"
    )
    email_alert.send_email_alert(
        image_path=payload.get("image_path"),
        violation_tags=payload.get("violation_tags"),
        location=payload.get("location"),
        datetime_str=payload.get("datetime_str"),
        camera_name=payload.get("camera_name"),
        camera_id=payload.get("camera_id"),
        area_names=payload.get("area_names"),
        image_basename=payload.get("image_basename"),
        attachment_bytes=payload.get("attachment_bytes"),
        attachment_filename=payload.get("attachment_filename"),
        alert_level=0,
        recipient_role_label="Configured recipient",
        escalation_note="No assigned supervisors found for this camera in User Assignment.",
    )


def enqueue_hierarchical_alert(
    image_path=None,
    violation_tags=None,
    location=None,
    datetime_str=None,
    camera_name=None,
    camera_id=None,
    area_names=None,
    image_basename=None,
    zone_id=None,
):
    """Send violation emails to assigned users: camera -> zone -> location (2 hr apart)."""
    from services import email_alert

    if not email_alert.is_email_configured():
        print("Email skipped: configure SENDER_EMAIL, RECEIVER_EMAIL, EMAIL_PASSWORD in .env")
        return False

    attachment_bytes, attachment_filename = email_alert._resolve_attachment(
        image_path, image_basename
    )
    payload = {
        "image_path": image_path,
        "violation_tags": violation_tags,
        "location": location,
        "datetime_str": datetime_str,
        "camera_name": camera_name,
        "camera_id": camera_id,
        "area_names": area_names,
        "image_basename": image_basename,
        "attachment_bytes": attachment_bytes,
        "attachment_filename": attachment_filename,
    }

    info = recipients_for_violation(
        camera_id=camera_id,
        location_name=location,
        zone_id=zone_id,
    )
    delay_sec = _delay_sec()
    scheduled = 0

    def run_level(level, people):
        nonlocal scheduled
        for person in people:
            scheduled += 1
            threading.Thread(
                target=_send_one,
                args=(person, payload, level, delay_sec),
                daemon=False,
            ).start()

    for level in (1, 2, 3):
        people = info.get("levels", {}).get(level) or []
        if people:
            run_level(level, people)

    if scheduled == 0:
        threading.Thread(target=_fallback_receiver, args=(payload,), daemon=False).start()
        return False

    print(
        f"Escalation queued for {info.get('camera_id') or camera_name or 'camera'}: "
        f"L1={len(info['levels'][1])}, L2={len(info['levels'][2])}, "
        f"L3={len(info['levels'][3])} (delay={delay_sec}s between levels)"
    )
    return True
