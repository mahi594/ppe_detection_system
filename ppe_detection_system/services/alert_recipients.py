"""Resolve violation email recipients from User Assignment records."""
from __future__ import annotations

from services.user_scope import (
    ROLE_CAMERA_OPERATOR,
    ROLE_LOCATION_MANAGER,
    ROLE_SYSTEM_ADMIN,
    ROLE_ZONE_SUPERVISOR,
    ROLE_LABELS,
    normalize_role,
    resolve_user_access,
)

ALERT_LEVELS = (
    (1, ROLE_CAMERA_OPERATOR, "Camera Supervisor"),
    (2, ROLE_ZONE_SUPERVISOR, "Zone Supervisor"),
    (3, ROLE_LOCATION_MANAGER, "Location Manager"),
)


def _load_active_users():
    from services import users

    return [
        u for u in users._read_data().get("users", [])
        if u.get("active", True)
    ]


def recipients_for_violation(camera_id=None, location_name=None, zone_id=None):
    """
    Return assigned recipients grouped by escalation level for a camera violation.

    Levels (bottom-up):
      1 — camera_operator (Camera Supervisor)
      2 — zone_supervisor (Zone Supervisor)
      3 — location_manager (Location Manager)
    """
    cid = (camera_id or "").strip()
    loc = (location_name or "").strip()
    zid = (zone_id or "").strip()

    if cid and (not loc or not zid):
        try:
            from services import camera_policies as cam_policies

            cam = cam_policies.get_camera(cid)
            if cam:
                loc = loc or (cam.get("location_name") or "").strip()
                zid = zid or (cam.get("location_area_id") or "").strip()
        except Exception:
            pass

    grouped = {1: [], 2: [], 3: []}
    seen = {1: set(), 2: set(), 3: set()}

    for raw in _load_active_users():
        role = normalize_role(raw.get("role"))
        if role == ROLE_SYSTEM_ADMIN:
            continue
        email = (raw.get("email") or "").strip()
        if not email:
            continue

        access = resolve_user_access(raw)
        if cid:
            allowed = set(access.get("allowed_camera_ids") or [])
            if cid not in allowed:
                continue

        for level, role_key, label in ALERT_LEVELS:
            if role != role_key:
                continue
            key = email.casefold()
            if key in seen[level]:
                break
            seen[level].add(key)
            grouped[level].append({
                "email": email,
                "name": (raw.get("name") or raw.get("username") or email).strip(),
                "role": role,
                "role_label": label,
                "level": level,
                "level_label": ROLE_LABELS.get(role, label),
            })
            break

    return {
        "camera_id": cid,
        "location_name": loc,
        "zone_id": zid,
        "levels": grouped,
        "total": sum(len(grouped[lvl]) for lvl in grouped),
    }
