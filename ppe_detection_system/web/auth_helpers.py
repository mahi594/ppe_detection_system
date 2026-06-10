"""Shared auth helpers for dashboard routes."""
from flask import jsonify, redirect, session, url_for


def get_user_locations():
    """Return None (all locations) for admin, else list of locations for the current user."""
    u = session.get("user")
    if not u:
        return None
    if (u.get("role") or "").lower() == "admin":
        return None
    return u.get("locations") or []


def current_username():
    return ((session.get("user") or {}).get("username") or "").strip()


def require_login():
    """Return (None, None) if logged in, else (error_response, status_code)."""
    if not session.get("user"):
        return jsonify({"error": "Not logged in"}), 401
    return None, None


def require_admin():
    """Return (None, None) if admin, else (error_response, status_code)."""
    err, code = require_login()
    if err is not None:
        return err, code
    if (session["user"].get("role") or "").lower() != "admin":
        return jsonify({"error": "Admin only"}), 403
    return None, None


def require_login_page():
    """Return redirect to login if not authenticated, else None."""
    if not session.get("user"):
        return redirect(url_for("auth.login_page"))
    return None


def require_admin_page():
    """Return redirect if not admin (after login check), else None."""
    redirect_resp = require_login_page()
    if redirect_resp is not None:
        return redirect_resp
    err, _code = require_admin()
    if err is not None:
        return redirect(url_for("pages.dashboard_v2"))
    return None
