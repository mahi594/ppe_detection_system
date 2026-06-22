"""User management API routes (system admin only)."""
from flask import Blueprint, jsonify, request

from services import camera_policies as cam_policies
from services import users
from services.user_scope import ALL_ROLES, ROLE_LABELS, ROLE_SYSTEM_ADMIN
from web.auth_helpers import get_user_access, require_user_management

users_bp = Blueprint("users", __name__)


def _scope_options():
    tree = cam_policies.get_hierarchy_tree()
    locations = []
    zones = []
    cameras = []
    for loc in tree:
        loc_name = (loc.get("name") or "").strip()
        if loc_name:
            locations.append({"id": loc_name, "name": loc_name})
        for zone in loc.get("zones") or []:
            zid = (zone.get("id") or "").strip()
            zname = (zone.get("name") or "").strip() or zid
            if zid:
                zones.append({
                    "id": zid,
                    "name": zname,
                    "location_name": loc_name,
                })
            for cam in zone.get("cameras") or []:
                cid = (cam.get("id") or "").strip()
                cname = (cam.get("name") or "").strip() or cid
                if cid:
                    cameras.append({
                        "id": cid,
                        "name": cname,
                        "zone_id": zid,
                        "zone_name": zname,
                        "location_name": loc_name,
                    })
    return {"locations": locations, "zones": zones, "cameras": cameras}


@users_bp.route("/api/users/roles")
def api_user_roles():
    err, code = require_user_management()
    if err is not None:
        return err, code
    roles = [
        {"id": role, "label": ROLE_LABELS.get(role, role)}
        for role in sorted(ALL_ROLES)
    ]
    return jsonify(roles)


@users_bp.route("/api/users/scope-options")
def api_scope_options():
    err, code = require_user_management()
    if err is not None:
        return err, code
    return jsonify(_scope_options())


@users_bp.route("/api/users", methods=["GET"])
def api_list_users():
    err, code = require_user_management()
    if err is not None:
        return err, code
    return jsonify(users.list_users())


@users_bp.route("/api/users", methods=["POST"])
def api_create_user():
    err, code = require_user_management()
    if err is not None:
        return err, code
    data = request.get_json(silent=True) or {}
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
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, "user": user})


@users_bp.route("/api/users/<user_id>", methods=["PUT"])
def api_update_user(user_id):
    err, code = require_user_management()
    if err is not None:
        return err, code
    data = request.get_json(silent=True) or {}
    try:
        user = users.update_user(user_id, data)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, "user": user})


@users_bp.route("/api/users/<user_id>", methods=["DELETE"])
def api_delete_user(user_id):
    err, code = require_user_management()
    if err is not None:
        return err, code
    access = get_user_access()
    if access and (access.get("id") or "") == (user_id or "").strip():
        return jsonify({"error": "You cannot delete your own account"}), 400
    try:
        users.delete_user(user_id)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True})
