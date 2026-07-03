"""Response-based hierarchical violation email escalation."""
from __future__ import annotations

import os
import threading
import time
from urllib.parse import quote

from services.alert_escalation_store import (
    acknowledge,
    create_escalation,
    find_active_by_image,
    is_level_acked,
    mark_level_sent,
    register_ack_token,
)
from services.alert_recipients import recipients_for_violation

_shutdown = threading.Event()


def request_shutdown():
    """Signal background escalation threads to stop (called on server shutdown)."""
    _shutdown.set()


def _interruptible_sleep(seconds):
    """Sleep in short slices so Ctrl+C / server shutdown is not blocked for minutes."""
    remaining = max(0.0, float(seconds))
    while remaining > 0 and not _shutdown.is_set():
        step = min(0.5, remaining)
        time.sleep(step)
        remaining -= step


def _delay_sec():
    env_val = os.getenv("ALERT_ESCALATION_DELAY_SEC") #from .env file
    if env_val:
        try:
            return max(0, int(env_val))
        except ValueError:
            pass
    try:
        from config.settings import ALERT_ESCALATION_DELAY_SEC
        return max(0, int(ALERT_ESCALATION_DELAY_SEC)) #from settings.py file
    except Exception:
        return 120


def _ack_base_url():
    return (os.getenv("DASHBOARD_BASE_URL") or "http://127.0.0.1:5000").rstrip("/")


def violation_lookup_url(violation_id="", image_basename="", ack_token=""):
    """Dashboard violation-lookup deep link (optional ack token records email response)."""
    parts = ["view=violation-lookup"]
    vid = (violation_id or "").strip()
    if vid:
        parts.append("id=" + quote(vid, safe=""))
    img = (image_basename or "").strip()
    if img:
        parts.append("image=" + quote(img, safe=""))
    tok = (ack_token or "").strip()
    if tok:
        parts.append("ack=" + quote(tok, safe=""))
    return f"{_ack_base_url()}/dashboard-v2?" + "&".join(parts)


def _format_wait(delay_sec):
    if delay_sec >= 3600 and delay_sec % 3600 == 0:
        hours = delay_sec // 3600
        return f"{hours} hour(s)"
    mins = max(1, delay_sec // 60) if delay_sec else 0
    return f"{mins} minute(s)"


def _escalation_note(level, delay_sec):
    wait = _format_wait(delay_sec)
    if level == 1:
        return (
            "Immediate — first alert (Level 1: Camera Supervisor). "
            "Respond via the link in this email or in the dashboard within "
            f"{wait} to prevent escalation to Zone Supervisor."
        )
    if level == 2:
        return (
            f"Level 1 did not respond within {wait}. "
            "You are receiving Level 2 (Zone Supervisor). "
            f"Respond within {wait} to prevent escalation to Location Manager."
        )
    return (
        f"Level 2 did not respond within {wait}. "
        "Final escalation — Level 3 (Location Manager)."
    )


def _send_one(person, payload, level, delay_sec, esc_id):
    from services import email_alert

    role_label = person.get("role_label") or "Supervisor"
    email = person.get("email") or ""
    token = register_ack_token(esc_id, level, email)
    from services import alert_escalation_store as store

    rec = store.get_escalation(esc_id) or {}
    vid = (rec.get("violation_id") or "").strip()
    if not vid and payload.get("image_basename"):
        try:
            from services import violations_log as vlog

            row = vlog.get_violation_by_file(payload["image_basename"])
            if row:
                vid = (row.get("id") or "").strip()
        except Exception:
            pass
    ack_url = violation_lookup_url(vid, payload.get("image_basename"), token)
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
        to_email=email,
        recipient_name=person.get("name"),
        alert_level=level,
        recipient_role_label=role_label,
        escalation_note=note,
        ack_url=ack_url,
    )
    if ok:
        mark_level_sent(esc_id, level)
        print(
            f"Violation alert Level {level} -> {role_label}: {email} "
            f"({payload.get('camera_name') or payload.get('camera_id') or 'camera'})"
        )
    return ok


def _run_escalation_chain(esc_id, info, payload, delay_sec):
    from services import alert_escalation_store as store

    levels = info.get("levels") or {}

    def wait_after_level(level):
        if delay_sec <= 0 or _shutdown.is_set():
            return
        rec = store.get_escalation(esc_id)
        sent_at = ((rec or {}).get("levels") or {}).get(str(level), {}).get("sent_at")
        if not sent_at:
            _interruptible_sleep(delay_sec)
            return
        remaining = delay_sec - (time.time() - float(sent_at))
        if remaining > 0:
            _interruptible_sleep(remaining)

    for level in (1, 2, 3):
        if _shutdown.is_set():
            return
        rec = store.get_escalation(esc_id)
        if not rec or rec.get("status") != "active":
            return
        if level > 1:
            prev = level - 1
            rec = store.get_escalation(esc_id)
            if is_level_acked(rec, prev):
                print(
                    f"Escalation {esc_id}: Level {prev} responded — "
                    f"skipping Level {level}+"
                )
                return
            wait_after_level(prev)

        rec = store.get_escalation(esc_id)
        if not rec or rec.get("status") != "active":
            return
        if level > 1 and is_level_acked(rec, level - 1):
            print(f"Escalation {esc_id}: Level {level - 1} responded during wait — stopping")
            return

        people = levels.get(level) or []
        if not people:
            continue
        for person in people:
            _send_one(person, payload, level, delay_sec, esc_id)


def user_escalation_level_for_camera(access, camera_id):
    """Highest escalation level (1–3) this login may respond at for a camera."""
    from services.user_scope import (
        ROLE_CAMERA_OPERATOR,
        ROLE_LOCATION_MANAGER,
        ROLE_ZONE_SUPERVISOR,
        normalize_role,
    )

    if not access or access.get("full_access"):
        return 3
    cid = (camera_id or "").strip()
    allowed = set(access.get("allowed_camera_ids") or [])
    if cid and cid not in allowed:
        return 0
    role = normalize_role(access.get("role") or "")
    if role == ROLE_LOCATION_MANAGER:
        return 3
    if role == ROLE_ZONE_SUPERVISOR:
        return 2
    if role == ROLE_CAMERA_OPERATOR:
        return 1
    return 0


def acknowledge_from_dashboard(access, image_basename):
    """Dashboard OR-path: logged-in supervisor acknowledges an open alert."""
    image = (image_basename or "").strip()
    if not image:
        return False, "Missing violation image."
    rec = find_active_by_image(image)
    if not rec:
        return False, "No active escalation alert for this violation."
    level = user_escalation_level_for_camera(access, rec.get("camera_id"))
    if level < 1:
        return False, "Your role cannot respond to alerts for this camera."
    who = (access.get("email") or access.get("username") or "dashboard user").strip()
    ok, updated = acknowledge(
        rec["id"],
        level,
        via="dashboard",
        who=who,
        cascade=True,
    )
    if not ok:
        return False, "Could not record response."
    return True, updated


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
    violation_id=None,
):
    """Send L1 immediately; L2/L3 only if previous level did not respond within delay_sec."""
    from services import email_alert

    if not email_alert.is_email_configured():
        print("Email skipped: configure SENDER_EMAIL and EMAIL_PASSWORD in .env")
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
    total_people = sum(len(info.get("levels", {}).get(lvl) or []) for lvl in (1, 2, 3))

    if total_people == 0:
        print(
            "Email skipped: no User Assignment recipients for this camera "
            f"({camera_id or camera_name or 'unknown'}). "
            "Assign Camera Supervisor, Zone Supervisor, or Location Manager."
        )
        return False

    violation_id = (violation_id or "").strip()
    if not violation_id and image_basename:
        try:
            from services import violations_log as vlog

            row = vlog.get_violation_by_file(image_basename)
            if row:
                violation_id = (row.get("id") or "").strip()
        except Exception:
            pass

    esc = create_escalation(
        image_basename=image_basename,
        camera_id=camera_id,
        violation_id=violation_id,
        delay_sec=delay_sec,
    )
    if not esc:
        return False

    threading.Thread(
        target=_run_escalation_chain,
        args=(esc["id"], info, payload, delay_sec),
        daemon=True,
        name=f"alert-esc-{esc['id']}",
    ).start()

    print(
        f"Response-based escalation started for {info.get('camera_id') or camera_name or 'camera'} "
        f"(esc={esc['id']}, delay={delay_sec}s between levels, "
        f"L1={len(info['levels'][1])}, L2={len(info['levels'][2])}, L3={len(info['levels'][3])})"
    )
    return True
