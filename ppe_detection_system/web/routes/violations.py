"""Violations API, KPIs, and media serving routes."""
import io
import os

from flask import Blueprint, jsonify, request, send_file, session

from services import notifications_store as notif_store
from services import violations_log as vlog
from web.auth_helpers import current_username, get_user_locations, require_login
from web.media_helpers import video_mime_for_path

violations_bp = Blueprint("violations", __name__)


@violations_bp.before_request
def _require_login_for_violations_api():
    err, code = require_login()
    if err is not None:
        return err, code


def _violation_detail_payload(violation_id, locations, username):
    violation = vlog.get_violation_by_id(violation_id, locations)
    if not violation:
        return None
    violation["user_remarks"] = notif_store.remarks_text(username, violation.get("image"))
    related = vlog.get_violations_for_camera(
        violation.get("camera_id"),
        locations=locations,
        exclude_id=violation.get("id"),
        limit=50,
    )
    notif_store.attach_user_remarks(related, username)
    return {"violation": violation, "related": related}


@violations_bp.route("/api/me")
def api_me():
    return jsonify(session["user"])

#Counts by violation type (legacy dashboard)
@violations_bp.route("/api/kpis")
def api_kpis():
    return jsonify(vlog.get_kpis(get_user_locations()))


@violations_bp.route("/api/process-categories")
def api_process_categories():
    return jsonify(vlog.get_process_category_choices())


@violations_bp.route("/api/violations")
def api_violations():
    """List all violations for the user's locations (newest first)."""
    violations = vlog.get_all_violations(get_user_locations())
    notif_store.attach_user_remarks(violations, current_username())
    return jsonify(violations)


@violations_bp.route("/api/violation/<violation_id>")
def api_violation_detail(violation_id):
    """Return one violation plus related rows from the same camera."""
    payload = _violation_detail_payload(
        violation_id, get_user_locations(), current_username()
    )
    if not payload:
        return jsonify({"error": "Violation not found"}), 404
    return jsonify(payload)


@violations_bp.route("/api/violations/delete", methods=["POST"])
def api_delete_violations():
    """Permanently delete violation snapshot(s) from DB and disk."""
    data = request.get_json(silent=True) or {}
    images = list(data.get("images") or [])
    single = (data.get("image") or "").strip()
    if single:
        images.insert(0, single)
    images = [str(img).strip() for img in images if str(img).strip()]
    if not images:
        return jsonify({"error": "Provide 'image' or 'images'"}), 400
    deleted = vlog.delete_violations_by_images(images, get_user_locations())
    return jsonify({"ok": True, "deleted": deleted, "requested": len(images)})


@violations_bp.route("/violations/<path:filename>")
def serve_violation_file(filename):
    """Serve a violation image from DB or a clip from disk, with location access checks."""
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

    mime = video_mime_for_path(filename)
    if mime:
        return send_file(
            filepath,
            mimetype=mime,
            as_attachment=False,
            conditional=True,
            etag=False,
        )
    return jsonify({"error": "Unsupported file type"}), 400
