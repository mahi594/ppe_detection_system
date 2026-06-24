"""Shared auth helpers for dashboard routes."""
from flask import jsonify, redirect, request, session, url_for

from services.user_scope import (
    ROLE_SYSTEM_ADMIN,
    camera_allowed,
    resolve_user_access,
)


def get_user_access():
    """Return resolved access dict for the logged-in user."""
    u = session.get("user")
    if not u:
        return None
    if u.get("can_manage_users") is not None:
        return u
    access = resolve_user_access(u)
    session["user"] = access
    return access


def get_user_locations():
    """Legacy: None = all locations; else list of location names."""
    access = get_user_access()
    if not access:
        return None
    if access.get("full_access"):
        return None
    locs = access.get("allowed_location_names") or []
    return list(locs)


def current_username():
    access = get_user_access()
    if not access:
        return ""
    return (access.get("username") or access.get("email") or "").strip()


def user_can_access_camera(camera_id):
    return camera_allowed(get_user_access(), camera_id)


def require_login():
    if not session.get("user"):
        return jsonify({"error": "Not logged in"}), 401
    return None, None


def require_system_admin():
    err, code = require_login()
    if err is not None:
        return err, code
    access = get_user_access()
    if (access.get("role") or "") != ROLE_SYSTEM_ADMIN:
        return jsonify({"error": "System admin only"}), 403
    return None, None


def require_admin():
    """Backward-compatible alias for system admin."""
    return require_system_admin()


def require_user_management():
    err, code = require_login()
    if err is not None:
        return err, code
    access = get_user_access()
    if not access.get("can_manage_users"):
        return jsonify({"error": "Forbidden"}), 403
    return None, None


def require_camera_setup(camera_id=None):
    err, code = require_login()
    if err is not None:
        return err, code
    access = get_user_access()
    if not access.get("can_manage_camera_setup"):
        return jsonify({"error": "Camera setup not permitted for your role"}), 403
    if camera_id and not user_can_access_camera(camera_id):
        return jsonify({"error": "Camera not in your scope"}), 403
    return None, None


def require_violation_delete():
    err, code = require_login()
    if err is not None:
        return err, code
    access = get_user_access()
    if not access.get("can_delete_violations"):
        return jsonify({"error": "Delete not permitted for your role"}), 403
    return None, None


def require_login_page():
    if not session.get("user"):
        next_path = request.full_path if request.full_path else request.path
        return redirect(url_for("auth.login_page", next=next_path))
    return None


def require_system_admin_page():
    redirect_resp = require_login_page()
    if redirect_resp is not None:
        return redirect_resp
    err, _code = require_system_admin()
    if err is not None:
        return redirect(url_for("pages.dashboard_v2"))
    return None


def require_admin_page():
    return require_system_admin_page()


def require_setup_page():
    redirect_resp = require_login_page()
    if redirect_resp is not None:
        return redirect_resp
    access = get_user_access()
    if not access or not access.get("can_manage_camera_setup"):
        return redirect(url_for("pages.dashboard_v2"))
    return None


def require_user_management_page():
    redirect_resp = require_login_page()
    if redirect_resp is not None:
        return redirect_resp
    access = get_user_access()
    if not access or not access.get("can_manage_users"):
        return redirect(url_for("pages.dashboard_v2"))
    return None
