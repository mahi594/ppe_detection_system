"""Shared auth helpers for dashboard routes."""
from flask import jsonify, session


def get_user_locations():
    """Return None (all locations) for admin, else list of locations for the current user."""
    u = session.get("user")
    if not u:
        return None
    if (u.get("role") or "").lower() == "admin":
        return None
    return u.get("locations") or []


def require_admin():
    """Return (None, None) if admin, else (error_response, status_code)."""
    if not session.get("user"):
        return jsonify({"error": "Not logged in"}), 401
    if (session["user"].get("role") or "").lower() != "admin":
        return jsonify({"error": "Admin only"}), 403
    return None, None
