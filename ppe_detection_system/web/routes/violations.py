"""Violations API, KPIs, and media serving routes."""
import io
import os

from flask import Blueprint, jsonify, redirect, request, send_file, session, url_for

from services import alert_escalation
from services import alert_escalation_store as escalation_store
from services import saved_filters as saved_filters_svc
from services import violations_log as vlog
from web.auth_helpers import get_user_access, require_login, require_violation_delete
from web.media_helpers import video_mime_for_path

violations_bp = Blueprint("violations", __name__)


@violations_bp.before_request
def _require_login_for_violations_api():
    if request.endpoint == "violations.escalation_ack_page":
        return None
    err, code = require_login()
    if err is not None:
        return err, code


def _violation_detail_payload(violation_id, access):
    violation = vlog.get_violation_by_id(violation_id, access=access)
    if not violation:
        return None
    related = vlog.get_violations_for_camera(
        violation.get("camera_id"),
        access=access,
        exclude_id=violation.get("id"),
        limit=50,
    )
    return {"violation": violation, "related": related}


@violations_bp.route("/api/me")
def api_me():
    access = get_user_access()
    if not access:
        return jsonify({"error": "Not logged in"}), 401
    return jsonify(access)


@violations_bp.route("/api/kpis")
def api_kpis():
    return jsonify(vlog.get_kpis(access=get_user_access()))


@violations_bp.route("/api/process-categories")
def api_process_categories():
    return jsonify(vlog.get_process_category_choices())


@violations_bp.route("/api/violations")
def api_violations():
    """List all violations for the user's scope (newest first)."""
    violations = vlog.get_all_violations(access=get_user_access())
    return jsonify(violations)


@violations_bp.route("/api/violation/<violation_id>")
def api_violation_detail(violation_id):
    """Return one violation plus related rows from the same camera."""
    payload = _violation_detail_payload(violation_id, get_user_access())
    if not payload:
        return jsonify({"error": "Violation not found"}), 404
    return jsonify(payload)


@violations_bp.route("/api/violations/delete", methods=["POST"])
def api_delete_violations():
    """Permanently delete violation snapshot(s) from DB and disk."""
    err, code = require_violation_delete()
    if err is not None:
        return err, code
    data = request.get_json(silent=True) or {}
    images = list(data.get("images") or [])
    single = (data.get("image") or "").strip()
    if single:
        images.insert(0, single)
    images = [str(img).strip() for img in images if str(img).strip()]
    if not images:
        return jsonify({"error": "Provide 'image' or 'images'"}), 400
    deleted = vlog.delete_violations_by_images(images, access=get_user_access())
    return jsonify({"ok": True, "deleted": deleted, "requested": len(images)})


def _saved_filter_user_key(access):
    return saved_filters_svc._user_key(
        (access.get("email") or "").strip(),
        (access.get("username") or "").strip(),
    )


@violations_bp.route("/api/saved-filters", methods=["GET"])
def api_list_saved_filters():
    """List saved dashboard filter presets for the logged-in user."""
    access = get_user_access()
    return jsonify({
        "filters": saved_filters_svc.list_filters(
            access.get("email") or "",
            access.get("username") or "",
        ),
        "user_key": _saved_filter_user_key(access),
    })


@violations_bp.route("/api/saved-filters", methods=["POST"])
def api_create_saved_filter():
    """Save the current dashboard filter criteria under a label."""
    access = get_user_access()
    data = request.get_json(silent=True) or {}
    label = (data.get("label") or "").strip()
    criteria = data.get("criteria") or {}
    try:
        entry = saved_filters_svc.create_filter(
            access.get("email") or "",
            label,
            criteria,
            username=access.get("username") or "",
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, "filter": entry})


@violations_bp.route("/api/saved-filters/<filter_id>", methods=["DELETE"])
def api_delete_saved_filter(filter_id):
    """Remove a saved dashboard filter preset."""
    access = get_user_access()
    if not saved_filters_svc.delete_filter(
        access.get("email") or "",
        filter_id,
        username=access.get("username") or "",
    ):
        return jsonify({"error": "Saved filter not found"}), 404
    return jsonify({"ok": True})


@violations_bp.route("/escalation/ack/<token>")
def escalation_ack_page(token):
    """Legacy email link — acknowledge then open violation lookup in the dashboard."""
    from flask import redirect, session

    from services import alert_escalation

    info = escalation_store.resolve_token(token)
    escalation_store.acknowledge_by_token(token)
    if info:
        esc = info.get("escalation") or {}
        url = alert_escalation.violation_lookup_url(
            esc.get("violation_id") or "",
            esc.get("image_basename") or "",
        )
        if not session.get("user"):
            return redirect(url_for("auth.login_page", next=url))
        return redirect(url)
    title = "Could not acknowledge"
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{title}</title>
<style>
body {{ font-family: system-ui, sans-serif; background: #0f1419; color: #e6edf3;
  display: flex; align-items: center; justify-content: center; min-height: 100vh; margin: 0; }}
.card {{ max-width: 28rem; padding: 1.5rem 1.75rem; border-radius: 12px;
  border: 1px solid #2a3647; background: #151b23; }}
h1 {{ font-size: 1.25rem; color: #ef4444; margin: 0 0 0.75rem; }}
p {{ margin: 0; line-height: 1.5; color: #b8c5d6; }}
a {{ color: #60a5fa; }}
</style></head><body><div class="card">
<h1>{title}</h1><p>Invalid or expired response link.</p>
<p style="margin-top:1rem"><a href="/dashboard-v2">Open dashboard</a></p>
</div></body></html>"""
    from flask import Response
    return Response(html, mimetype="text/html")


@violations_bp.route("/api/escalation/ack-by-token/<token>", methods=["POST"])
def api_escalation_ack_by_token(token):
    """Dashboard: record email response when opening violation lookup via ?ack= token."""
    access = get_user_access()
    if not access:
        return jsonify({"error": "Login required"}), 401
    ok, rec, message = escalation_store.acknowledge_by_token(token)
    if not ok:
        return jsonify({"error": message}), 400
    return jsonify({
        "ok": True,
        "message": message,
        "summary": escalation_store.escalation_summary(rec) if rec else None,
    })


@violations_bp.route("/api/escalation/status")
def api_escalation_status():
    """Dashboard: escalation state for a violation snapshot."""
    access = get_user_access()
    image = (request.args.get("image") or "").strip()
    rec = escalation_store.find_active_by_image(image)
    if not rec:
        return jsonify({"active": False, "can_ack": False})
    level = alert_escalation.user_escalation_level_for_camera(access, rec.get("camera_id"))
    return jsonify({
        "active": rec.get("status") == "active",
        "can_ack": level > 0 and rec.get("status") == "active",
        "user_level": level,
        "summary": escalation_store.escalation_summary(rec),
    })


@violations_bp.route("/api/escalation/ack", methods=["POST"])
def api_escalation_ack():
    """Dashboard OR-path: logged-in supervisor responds to an alert."""
    access = get_user_access()
    data = request.get_json(silent=True) or {}
    image = (data.get("image") or data.get("image_basename") or "").strip()
    ok, result = alert_escalation.acknowledge_from_dashboard(access, image)
    if not ok:
        msg = result if isinstance(result, str) else "Could not acknowledge alert."
        return jsonify({"error": msg}), 400
    return jsonify({
        "ok": True,
        "summary": escalation_store.escalation_summary(result),
    })


@violations_bp.route("/violations/<path:filename>")
def serve_violation_file(filename):
    """Serve a violation image from DB or a clip from disk, with access checks."""
    access = get_user_access()
    violation = vlog.get_violation_by_file(filename)
    if not violation:
        return jsonify({"error": "Not found"}), 404
    if not vlog.violation_access_allowed(violation, access=access):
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

    if (violation.get("image_raw") or "") == filename:
        blob, mime_type = vlog.get_violation_raw_image_blob(filename)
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
                mimetype="image/jpeg",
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
