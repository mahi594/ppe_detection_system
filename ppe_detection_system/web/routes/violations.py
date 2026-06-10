"""Violations API, KPIs, and media serving routes."""
import io
import os

from flask import Blueprint, jsonify, request, send_file, session

from services import notifications_store as notif_store
from services import violations_log as vlog
from web.auth_helpers import get_user_locations

violations_bp = Blueprint("violations", __name__)


@violations_bp.route("/api/me")
def api_me():
    if not session.get("user"):
        return jsonify({"error": "Not logged in"}), 401
    return jsonify(session["user"])


@violations_bp.route("/api/kpis")
def api_kpis():
    if not session.get("user"):
        return jsonify({"error": "Not logged in"}), 401
    locations = get_user_locations()
    return jsonify(vlog.get_kpis(locations))


@violations_bp.route("/api/process-categories")
def api_process_categories():
    if not session.get("user"):
        return jsonify({"error": "Not logged in"}), 401
    return jsonify(vlog.get_process_category_choices())


def _violation_detail_payload(violation_id, locations, username):
    violation = vlog.get_violation_by_id(violation_id, locations)
    if not violation:
        return None
    r = notif_store.get_remarks(username, violation.get("image"))
    violation["user_remarks"] = (r.get("remarks") or "").strip() if r else ""
    related = vlog.get_violations_for_camera(
        violation.get("camera_id"),
        locations=locations,
        exclude_id=violation.get("id"),
        limit=50,
    )
    for item in related:
        rr = notif_store.get_remarks(username, item.get("image"))
        item["user_remarks"] = (rr.get("remarks") or "").strip() if rr else ""
    return {"violation": violation, "related": related}


@violations_bp.route("/api/violations")
def api_violations():
    if not session.get("user"):
        return jsonify({"error": "Not logged in"}), 401
    locations = get_user_locations()
    violation_id = (request.args.get("id") or "").strip()
    if violation_id:
        payload = _violation_detail_payload(
            violation_id, locations, session["user"].get("username")
        )
        if not payload:
            return jsonify({"error": "Violation not found"}), 404
        return jsonify(payload)
    violations = vlog.get_all_violations(locations)
    username = session["user"].get("username")
    for v in violations:
        r = notif_store.get_remarks(username, v.get("image"))
        v["user_remarks"] = (r.get("remarks") or "").strip() if r else ""
    return jsonify(violations)


@violations_bp.route("/api/violation/<violation_id>")
@violations_bp.route("/api/violations/<violation_id>")
def api_violation_detail(violation_id):
    """Return one violation plus related rows from the same camera."""
    if not session.get("user"):
        return jsonify({"error": "Not logged in"}), 401
    locations = get_user_locations()
    payload = _violation_detail_payload(
        violation_id, locations, session["user"].get("username")
    )
    if not payload:
        return jsonify({"error": "Violation not found"}), 404
    return jsonify(payload)


@violations_bp.route("/api/violations/delete", methods=["POST"])
def api_delete_violations():
    """Permanently delete violation snapshot(s) from DB and disk."""
    if not session.get("user"):
        return jsonify({"error": "Not logged in"}), 401
    data = request.get_json(silent=True) or {}
    images = list(data.get("images") or [])
    single = (data.get("image") or "").strip()
    if single:
        images.insert(0, single)
    images = [str(img).strip() for img in images if str(img).strip()]
    if not images:
        return jsonify({"error": "Provide 'image' or 'images'"}), 400
    locations = get_user_locations()
    deleted = vlog.delete_violations_by_images(images, locations)
    return jsonify({"ok": True, "deleted": deleted, "requested": len(images)})


@violations_bp.route("/violations/<path:filename>")
def serve_violation_file(filename):
    """Serve a violation image from DB or a clip from disk, with location access checks."""
    if not session.get("user"):
        return jsonify({"error": "Not logged in"}), 401
    locations = get_user_locations()
    violation = vlog.get_violation_by_file(filename)
    if not violation:
        return jsonify({"error": "Not found"}), 404
    if not vlog.location_allowed(violation, locations):
        return jsonify({"error": "Forbidden"}), 403

    if (violation.get("image") or "") == filename:
        blob, mime_type = vlog.get_violation_image_blob(filename)
        if blob:
            return send_file(
                io.BytesIO(blob),
                mimetype=mime_type or "image/jpeg",
                download_name=filename,
                as_attachment=False,
                etag=False,
            )
        filepath = os.path.join(vlog.VIOLATIONS_DIR, filename)
        if os.path.isfile(filepath):
            return send_file(
                filepath,
                mimetype=mime_type or "image/jpeg",
                download_name=filename,
                as_attachment=False,
                etag=False,
            )
        return jsonify({"error": "Image not found"}), 404

    filepath = os.path.join(vlog.VIOLATIONS_DIR, filename)
    if not os.path.isfile(filepath):
        return jsonify({"error": "Not found"}), 404

    if filename.lower().endswith(".mp4"):
        return send_file(
            filepath,
            mimetype="video/mp4",
            as_attachment=False,
            conditional=True,
            etag=False,
        )
    if filename.lower().endswith(".avi"):
        return send_file(
            filepath,
            mimetype="video/x-msvideo",
            as_attachment=False,
            conditional=True,
            etag=False,
        )
    return jsonify({"error": "Unsupported file type"}), 400
