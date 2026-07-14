"""User management API routes (system admin only)."""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from services import camera_policies as cam_policies
from services import users
from services.user_scope import ALL_ROLES, ROLE_LABELS
from web.auth_helpers import get_user_access, parse_json, require_user_management

router = APIRouter(tags=["users"])


def _scope_options():
    tree = cam_policies.get_hierarchy_tree()
    locations = []
    zones = []
    cameras = []
    loc_names_with_cams = set()
    for loc in tree:
        loc_name = (loc.get("name") or "").strip()
        for zone in loc.get("zones") or []:
            zid = (zone.get("id") or "").strip()
            zname = (zone.get("name") or "").strip() or zid
            # Only zone-assigned cameras belong in user assignment.
            if not zid or zname.casefold() == "unassigned":
                continue
            zone_cams = []
            for cam in zone.get("cameras") or []:
                cid = (cam.get("id") or "").strip()
                cname = (cam.get("name") or "").strip() or cid
                if not cid:
                    continue
                entry = {
                    "id": cid,
                    "name": cname,
                    "zone_id": zid,
                    "zone_name": zname,
                    "location_name": loc_name,
                }
                zone_cams.append(entry)
                cameras.append(entry)
            if not zone_cams:
                continue
            zones.append({
                "id": zid,
                "name": zname,
                "location_name": loc_name,
            })
            if loc_name:
                loc_names_with_cams.add(loc_name)
    locations = [
        {"id": name, "name": name}
        for name in sorted(loc_names_with_cams)
    ]
    return {"locations": locations, "zones": zones, "cameras": cameras}


@router.get("/api/users/roles")
def api_user_roles(request: Request):
    err = require_user_management(request)
    if err is not None:
        return err
    return [
        {"id": role, "label": ROLE_LABELS.get(role, role)}
        for role in sorted(ALL_ROLES)
    ]


@router.get("/api/users/scope-options")
def api_scope_options(request: Request):
    err = require_user_management(request)
    if err is not None:
        return err
    return _scope_options()


@router.get("/api/users")
def api_list_users(request: Request):
    err = require_user_management(request)
    if err is not None:
        return err
    return users.list_users()


@router.post("/api/users")
async def api_create_user(request: Request):
    err = require_user_management(request)
    if err is not None:
        return err
    data = await parse_json(request)
    try:
        user = users.create_user(
            email=data.get("email"),
            password=data.get("password") or "",
            name=data.get("name") or "",
            role=data.get("role") or "camera_operator",
            scope_type=data.get("scope_type") or "camera",
            scope_ids=data.get("scope_ids") or [],
            username=data.get("username") or "",
        )
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    from services import live_sync
    live_sync.bump_revision("user-create")
    return {
        "ok": True,
        "user": user,
        "welcome_email_sent": bool(user.get("welcome_email_sent")),
        "welcome_email_error": user.get("welcome_email_error") or "",
    }


@router.put("/api/users/{user_id}")
async def api_update_user(request: Request, user_id: str):
    err = require_user_management(request)
    if err is not None:
        return err
    data = await parse_json(request)
    try:
        user = users.update_user(user_id, data)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    from services import live_sync
    live_sync.bump_revision("user-update")
    return {"ok": True, "user": user}


@router.delete("/api/users/{user_id}")
def api_delete_user(request: Request, user_id: str):
    err = require_user_management(request)
    if err is not None:
        return err
    access = get_user_access(request)
    if access and (access.get("id") or "") == (user_id or "").strip():
        return JSONResponse({"error": "You cannot delete your own account"}, status_code=400)
    try:
        users.delete_user(user_id)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    from services import live_sync
    live_sync.bump_revision("user-delete")
    return {"ok": True}
