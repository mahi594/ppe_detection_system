"""Notification and remarks API routes."""
from flask import Blueprint, jsonify, request, session

from services import notifications_store as notif_store
from services import violations_log as vlog
from web.auth_helpers import get_user_locations

notifications_bp = Blueprint("notifications", __name__)


@notifications_bp.route("/api/notifications")
def api_notifications():
    """Recent violations for user's locations with read/unread flag. Limit 50."""
    if not session.get("user"):
        return jsonify({"error": "Not logged in"}), 401
    locations = get_user_locations()
    violations = vlog.get_all_violations(locations)
    read_ids = notif_store.get_read_ids(session["user"].get("username"))
    limit = min(int(request.args.get("limit", 50)), 100)
    result = []
    for v in violations[:limit]:
        img = v.get("image") or ""
        result.append({**v, "read": img in read_ids})
    unread_count = sum(1 for r in result if not r.get("read"))
    return jsonify({"violations": result, "unread_count": unread_count})


@notifications_bp.route("/api/notifications/mark_read", methods=["POST"])
def api_mark_read():
    if not session.get("user"):
        return jsonify({"error": "Not logged in"}), 401
    username = session["user"].get("username")
    data = request.get_json(silent=True) or {}
    if data.get("images"):
        notif_store.mark_all_read(username, data["images"])
    elif data.get("image"):
        notif_store.mark_read(username, data["image"])
    else:
        return jsonify({"error": "Provide 'image' or 'images'"}), 400
    return jsonify({"ok": True})


@notifications_bp.route("/api/notifications/submit_remarks", methods=["POST"])
def api_submit_remarks():
    """Submit remarks for a violation; once submitted, it is removed from the review list."""
    if not session.get("user"):
        return jsonify({"error": "Not logged in"}), 401
    username = session["user"].get("username")
    data = request.get_json(silent=True) or {}
    image_basename = (data.get("image") or "").strip()
    remarks = (data.get("remarks") or "").strip()
    process_category = (data.get("process_category") or "").strip()
    if not image_basename:
        return jsonify({"error": "Provide 'image' (violation image basename)"}), 400
    if not remarks:
        return jsonify({"error": "Remarks are required"}), 400
    if not process_category:
        return jsonify({"error": "Process safety category is required"}), 400
    vlog.update_violation_process_category(image_basename, process_category)
    notif_store.submit_remarks(username, image_basename, remarks)
    return jsonify({"ok": True})
