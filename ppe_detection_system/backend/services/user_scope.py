"""Resolve user role + scope into allowed cameras and permissions."""
from __future__ import annotations

ROLE_SYSTEM_ADMIN = "system_admin"
ROLE_LOCATION_MANAGER = "location_manager"
ROLE_ZONE_SUPERVISOR = "zone_supervisor"
ROLE_CAMERA_OPERATOR = "camera_operator"

ALL_ROLES = frozenset({
    ROLE_SYSTEM_ADMIN,
    ROLE_LOCATION_MANAGER,
    ROLE_ZONE_SUPERVISOR,
    ROLE_CAMERA_OPERATOR,
})

_ROLE_RANK = {
    ROLE_CAMERA_OPERATOR: 0,
    ROLE_ZONE_SUPERVISOR: 1,
    ROLE_LOCATION_MANAGER: 2,
    ROLE_SYSTEM_ADMIN: 3,
}

ROLE_LABELS = {
    ROLE_SYSTEM_ADMIN: "System Admin",
    ROLE_LOCATION_MANAGER: "Location Manager",
    ROLE_ZONE_SUPERVISOR: "Zone Supervisor",
    ROLE_CAMERA_OPERATOR: "Camera Operator",
}

_LEGACY_ROLE_MAP = {
    "admin": ROLE_SYSTEM_ADMIN,
    "supervisor": ROLE_LOCATION_MANAGER,
    "viewer": ROLE_CAMERA_OPERATOR,
}


def normalize_role(role):
    r = (role or ROLE_CAMERA_OPERATOR).strip().lower()
    return _LEGACY_ROLE_MAP.get(r, r)


def _norm_loc(name):
    return (name or "").strip().casefold()


def _scope_label(scope_type, scope_ids, allowed_camera_ids):
    if scope_type == "system":
        return "All sites"
    if scope_type == "location":
        names = ", ".join(scope_ids) if scope_ids else "—"
        return f"Locations: {names}"
    if scope_type == "zone":
        return f"{len(scope_ids or [])} zone(s), {len(allowed_camera_ids or [])} camera(s)"
    if scope_type == "camera":
        return f"{len(allowed_camera_ids or [])} camera(s)"
    return "—"


def _permissions_for_role(role):
    role = normalize_role(role)
    return {
        "can_manage_users": role == ROLE_SYSTEM_ADMIN,
        "can_manage_locations": role == ROLE_SYSTEM_ADMIN,
        "can_manage_camera_setup": role in (
            ROLE_SYSTEM_ADMIN,
            ROLE_LOCATION_MANAGER,
            ROLE_ZONE_SUPERVISOR,
        ),
        "can_delete_violations": role in (
            ROLE_SYSTEM_ADMIN,
            ROLE_LOCATION_MANAGER,
        ),
        "can_hide_violations": role in (
            ROLE_SYSTEM_ADMIN,
            ROLE_LOCATION_MANAGER,
            ROLE_ZONE_SUPERVISOR,
        ),
    }


def infer_scope_from_user(raw_user):
    """Return (scope_type, scope_ids) from stored user record."""
    role = normalize_role(raw_user.get("role"))
    scope_type = (raw_user.get("scope_type") or "").strip().lower()
    scope_ids = [str(x).strip() for x in (raw_user.get("scope_ids") or []) if str(x).strip()]

    if scope_type in ("system", "location", "zone", "camera"):
        return scope_type, scope_ids

    if role == ROLE_SYSTEM_ADMIN:
        return "system", []
    if role == ROLE_LOCATION_MANAGER:
        locs = scope_ids or list(raw_user.get("locations") or [])
        return "location", locs
    if role == ROLE_ZONE_SUPERVISOR:
        return "zone", scope_ids
    if role == ROLE_CAMERA_OPERATOR:
        if scope_ids:
            return "camera", scope_ids
        return "camera", []

    legacy_locs = list(raw_user.get("locations") or [])
    if legacy_locs:
        return "location", legacy_locs
    return "camera", scope_ids


def resolve_user_access(raw_user):
    """Expand role + scope into session-safe access dict."""
    from services import camera_policies as cam_policies

    role = normalize_role(raw_user.get("role"))
    scope_type, scope_ids = infer_scope_from_user(raw_user)
    perms = _permissions_for_role(role)

    if role == ROLE_SYSTEM_ADMIN:
        scope_type = "system"
        scope_ids = []

    cameras = cam_policies.get_cameras()
    allowed_camera_ids = set()
    allowed_location_names = set()
    allowed_zone_ids = set()

    if scope_type == "system":
        access = {
            "id": raw_user.get("id") or "",
            "email": raw_user.get("email") or "",
            "name": raw_user.get("name") or raw_user.get("username") or "",
            "username": raw_user.get("username") or raw_user.get("email") or "",
            "role": role,
            "role_label": ROLE_LABELS.get(role, role),
            "scope_type": "system",
            "scope_ids": [],
            "scope_label": _scope_label("system", [], None),
            "full_access": True,
            "allowed_camera_ids": None,
            "allowed_location_names": None,
            "allowed_zone_ids": None,
            "must_reset_password": bool(raw_user.get("must_reset_password")),
            **perms,
        }
        return access

    scope_loc = {_norm_loc(x) for x in scope_ids}
    scope_zone = {x.strip() for x in scope_ids}
    scope_cam = {x.strip() for x in scope_ids}

    for cam in cameras:
        cid = (cam.get("id") or "").strip()
        if not cid:
            continue
        loc_raw = (cam.get("location_name") or "").strip()
        loc_key = _norm_loc(loc_raw)
        zid = (cam.get("location_area_id") or "").strip()
        include = False
        if scope_type == "location" and loc_key and loc_key in scope_loc:
            include = True
        elif scope_type == "zone" and zid and zid in scope_zone:
            include = True
        elif scope_type == "camera" and cid in scope_cam:
            include = True
        if include:
            allowed_camera_ids.add(cid)
            if loc_raw:
                allowed_location_names.add(loc_raw)
            if zid:
                allowed_zone_ids.add(zid)

    access = {
        "id": raw_user.get("id") or "",
        "email": raw_user.get("email") or "",
        "name": raw_user.get("name") or raw_user.get("username") or "",
        "username": raw_user.get("username") or raw_user.get("email") or "",
        "role": role,
        "role_label": ROLE_LABELS.get(role, role),
        "scope_type": scope_type,
        "scope_ids": list(scope_ids),
        "scope_label": _scope_label(scope_type, scope_ids, allowed_camera_ids),
        "full_access": False,
        "allowed_camera_ids": sorted(allowed_camera_ids),
        "allowed_location_names": sorted(allowed_location_names),
        "allowed_zone_ids": sorted(allowed_zone_ids),
        "must_reset_password": bool(raw_user.get("must_reset_password")),
        **perms,
    }
    return access


def merge_user_accesses(access_list):
    """Combine multiple assignment records that share one login."""
    items = [a for a in (access_list or []) if a]
    if not items:
        return None
    if len(items) == 1:
        return dict(items[0])

    must_reset = any(a.get("must_reset_password") for a in items)
    for access in items:
        if access.get("full_access"):
            out = dict(access)
            out["must_reset_password"] = must_reset
            return out

    role = max(items, key=lambda a: _ROLE_RANK.get(a.get("role"), 0)).get("role")
    perms = _permissions_for_role(role)

    allowed_camera_ids = set()
    allowed_location_names = set()
    allowed_zone_ids = set()
    scope_ids = []
    scope_types = set()
    primary = items[0]
    for access in items:
        if (access.get("name") or "").strip():
            primary = access
        allowed_camera_ids.update(access.get("allowed_camera_ids") or [])
        allowed_location_names.update(access.get("allowed_location_names") or [])
        allowed_zone_ids.update(access.get("allowed_zone_ids") or [])
        for sid in access.get("scope_ids") or []:
            sid = str(sid).strip()
            if sid and sid not in scope_ids:
                scope_ids.append(sid)
        st = (access.get("scope_type") or "").strip().lower()
        if st:
            scope_types.add(st)

    scope_type = next(iter(scope_types)) if len(scope_types) == 1 else "mixed"
    if scope_type == "mixed":
        scope_label = (
            f"{len(scope_ids)} assignment(s), "
            f"{len(allowed_camera_ids)} camera(s)"
        )
    else:
        scope_label = _scope_label(scope_type, scope_ids, allowed_camera_ids)

    merged = {
        "id": primary.get("id") or "",
        "email": primary.get("email") or "",
        "name": primary.get("name") or primary.get("username") or "",
        "username": primary.get("username") or primary.get("email") or "",
        "role": role,
        "role_label": ROLE_LABELS.get(role, role),
        "scope_type": scope_type,
        "scope_ids": scope_ids,
        "scope_label": scope_label,
        "full_access": False,
        "allowed_camera_ids": sorted(allowed_camera_ids),
        "allowed_location_names": sorted(allowed_location_names),
        "allowed_zone_ids": sorted(allowed_zone_ids),
        "linked_user_ids": [a.get("id") for a in items if a.get("id")],
        "must_reset_password": must_reset,
        **perms,
    }
    return merged


def filter_cameras(cameras, access):
    if not access or access.get("full_access"):
        return list(cameras or [])
    allowed = set(access.get("allowed_camera_ids") or [])
    return [c for c in (cameras or []) if (c.get("id") or "").strip() in allowed]


def camera_allowed(access, camera_id):
    if not access:
        return False
    if access.get("full_access"):
        return True
    cid = (camera_id or "").strip()
    return cid in set(access.get("allowed_camera_ids") or [])
