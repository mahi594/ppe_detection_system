"""Camera policies, areas, and camera media API routes."""
import os

from flask import Blueprint, Response, jsonify, request, send_file

from detection.video_source import open_ip_camera

from services import camera_policies as cam_policies
from services import violations_log as vlog
from services.user_scope import filter_cameras
from web.auth_helpers import (
    get_user_access,
    require_camera_setup,
    require_login,
    require_system_admin,
    user_can_access_camera,
)
from web.media_helpers import video_mime_for_path

cameras_bp = Blueprint("cameras", __name__)

#JSON list of rule types (ppe, person_detected, vehicle_detected, person_out_of_lane)
#Hardcoded in camera_policies.py → RULE_TYPES (not JSON)
@cameras_bp.route("/api/camera-policies/rule-types")
def api_rule_types():
    err, code = require_camera_setup()
    if err is not None:
        return err, code
    return jsonify(cam_policies.get_rule_types())


@cameras_bp.route("/api/camera-policies/cameras", methods=["GET", "POST"])
def api_cameras():
    if request.method == "GET":
        err, code = require_login()
        if err is not None:
            return err, code
        access = get_user_access()
        return jsonify(filter_cameras(cam_policies.get_cameras(), access))

    err, code = require_login()
    if err is not None:
        return err, code
    data = request.get_json(silent=True) or {}
    cam_id = (data.get("id") or data.get("camera_id") or "").strip() or None
    access = get_user_access()

    if data.get("clear_all_camera_details"):
        err, code = require_system_admin()
        if err is not None:
            return err, code
        return jsonify({"ok": True, "cleared": cam_policies.reset_all_cameras_detail()})

    if data.get("clear_camera_detail"):
        if not access.get("can_hide_violations"):
            return jsonify({"error": "Not permitted"}), 403
        if not cam_id:
            return jsonify({"error": "Camera id is required"}), 400
        if not user_can_access_camera(cam_id):
            return jsonify({"error": "Camera not in your scope"}), 403
        result = cam_policies.reset_violations_history(cam_id)
        if not result:
            return jsonify({"error": "Camera not found"}), 404
        return jsonify({"ok": True, **result})

    hide_image = (data.get("hide_violation_image") or "").strip()
    if data.get("hide_violation") and hide_image:
        if not access.get("can_hide_violations"):
            return jsonify({"error": "Not permitted"}), 403
        if not cam_id:
            return jsonify({"error": "Camera id is required"}), 400
        if not user_can_access_camera(cam_id):
            return jsonify({"error": "Camera not in your scope"}), 403
        if not cam_policies.hide_violation_snapshot(cam_id, hide_image):
            return jsonify({"error": "Camera not found"}), 404
        cam = cam_policies.get_camera(cam_id)
        return jsonify({
            "ok": True,
            "hidden_violation_images": (cam or {}).get("hidden_violation_images") or [],
        })

    err, code = require_system_admin()
    if err is not None:
        return err, code

    email_alerts = data.get("email_alerts") if "email_alerts" in data else None

    name = (data.get("name") or "").strip()
    if (
        cam_id
        and not name
        and "name" not in data
        and "source" not in data
        and "location_name" not in data
    ):
        return jsonify({"error": "Nothing to save"}), 400
    source = data.get("source", 0) if "source" in data else None
    location_name = (data.get("location_name") or "").strip() if "location_name" in data else None
    if cam_id and source is None and location_name is None and not name:
        return jsonify({"error": "Nothing to save"}), 400
    if source is None:
        existing = cam_policies.get_camera(cam_id)
        source = existing.get("source", 0) if existing else 0
    if location_name is None and cam_id:
        existing = cam_policies.get_camera(cam_id)
        location_name = (existing.get("location_name") or "") if existing else ""
    elif location_name is None:
        location_name = ""
    probe = {"source": source}
    if isinstance(source, str) and source.strip() and not source.strip().lower().startswith(("http://", "https://", "rtsp://")):
        if source.strip().lower().endswith(cam_policies.VIDEO_EXTENSIONS) and not cam_policies.camera_has_video_source(probe):
            return jsonify({
                "error": f"Video file not found: {source}. Check the path and filename (e.g. sample_video3.mp4).",
            }), 400
    try:
        new_id, violations_reset = cam_policies.save_camera(
            cam_id,
            name=name,
            source=source,
            location_name=location_name,
            email_alerts=email_alerts,
        )
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"ok": True, "id": new_id, "violations_reset": violations_reset})


@cameras_bp.route("/api/camera-policies/hierarchy")
def api_hierarchy():
    err, code = require_login()
    if err is not None:
        return err, code
    return jsonify(cam_policies.get_hierarchy_tree())


@cameras_bp.route("/api/camera-policies/cameras/<camera_id>/zone-assignment", methods=["POST"])
def api_camera_zone_assignment(camera_id):
    err, code = require_camera_setup(camera_id)
    if err is not None:
        return err, code
    data = request.get_json(silent=True) or {}
    try:
        zone = cam_policies.update_camera_zone_assignment(
            camera_id or "",
            data.get("location_area_id") or "",
            rule=(data.get("rule") or "ppe").strip(),
            detection_areas=data.get("detection_areas"),
            bounds=data.get("bounds"),
            rules=data.get("rules"),
        )
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"ok": True, "zone": zone})


@cameras_bp.route("/api/camera-policies/cameras/<camera_id>/configuration", methods=["POST"])
def api_save_camera_configuration(camera_id):
    err, code = require_camera_setup(camera_id)
    if err is not None:
        return err, code
    data = request.get_json(silent=True) or {}
    source = data.get("source") if "source" in data else None
    if source is not None and isinstance(source, str) and source.strip():
        src = source.strip()
        if src.lower().endswith(cam_policies.VIDEO_EXTENSIONS) and not src.lower().startswith(
            ("http://", "https://", "rtsp://")
        ):
            probe = {"source": source}
            if not cam_policies.camera_has_video_source(probe):
                return jsonify({
                    "error": f"Video file not found: {source}. Check the path and filename.",
                }), 400
    try:
        payload = cam_policies.save_camera_configuration(
            camera_id or "",
            data.get("location_area_id") or "",
            rule=(data.get("rule") or "ppe").strip(),
            detection_areas=data.get("detection_areas"),
            bounds=data.get("bounds"),
            source=source,
            email_alerts=data.get("email_alerts") if "email_alerts" in data else None,
            rules=data.get("rules"),
        )
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": str(e) or "Save failed"}), 500
    return jsonify({
        "ok": True,
        "assignment": {
            **(payload.get("assignment") or {}),
            "rules": cam_policies.normalize_camera_rules(
                (payload.get("assignment") or {}).get("rules"),
                (payload.get("assignment") or {}).get("rule"),
            ),
            "zones_saved": bool((payload.get("assignment") or {}).get("detection_areas")),
        },
        "zone": payload.get("zone"),
    })


@cameras_bp.route("/api/camera-policies/cameras/<camera_id>/detection-zone")
def api_camera_detection_zone(camera_id):
    err, code = require_login()
    if err is not None:
        return err, code
    areas = cam_policies.get_detection_areas_for_ui(camera_id or "")
    return jsonify({"zone": areas[0] if areas else None, "zones": areas})


@cameras_bp.route("/api/email-alert/status")
def api_email_alert_status():
    err, code = require_login()
    if err is not None:
        return err, code
    from services import email_alert
    return jsonify({
        "configured": email_alert.is_email_configured(),
        "filter_label": email_alert.email_alert_camera_filter_label(),
    })

#
@cameras_bp.route("/api/camera-policies/cameras/<camera_id>/detail-violations")
def api_camera_detail_violations(camera_id):
    """Violations filtered for camera detail (respects clear/hide prefs)."""
    err, code = require_login()
    if err is not None:
        return err, code
    if not user_can_access_camera(camera_id):
        return jsonify({"error": "Forbidden"}), 403
    violations = vlog.get_all_violations(access=get_user_access())
    cam = cam_policies.get_camera(camera_id or "")
    return jsonify({
        "violations": cam_policies.get_camera_detail_violations(camera_id or "", violations),
        "camera_id": camera_id,
        "location": (cam or {}).get("location_name") or "",
        "hidden_count": len((cam or {}).get("hidden_violation_images") or []),
        "detail_violations_since": (cam or {}).get("detail_violations_since") or "",
    })


@cameras_bp.route("/api/camera-policies/cameras/<camera_id>", methods=["DELETE"])
def api_delete_camera(camera_id):
    err, code = require_system_admin()
    if err is not None:
        return err, code
    cam_policies.delete_camera(camera_id or "")
    return jsonify({"ok": True})


@cameras_bp.route("/api/camera-policies/cameras/<camera_id>/areas", methods=["GET"])
def api_camera_areas(camera_id):
    err, code = require_camera_setup(camera_id)
    if err is not None:
        return err, code
    return jsonify(cam_policies.get_areas(camera_id or ""))


@cameras_bp.route("/api/camera-policies/cameras/<camera_id>/active-area", methods=["POST"])
def api_set_active_area(camera_id):
    """Set which linked zone is used for detection (Camera Setup selection)."""
    err, code = require_camera_setup(camera_id)
    if err is not None:
        return err, code
    data = request.get_json(silent=True) or {}
    area_id = (data.get("area_id") or "").strip()
    if not area_id:
        return jsonify({"error": "area_id is required"}), 400
    if not cam_policies.set_active_area(camera_id or "", area_id):
        return jsonify({"error": "Camera or area not found"}), 404
    cam = cam_policies.get_camera(camera_id or "")
    return jsonify({
        "ok": True,
        "active_area_id": (cam or {}).get("active_area_id") or "",
    })


@cameras_bp.route("/api/camera-policies/areas", methods=["POST"])
def api_save_area():
    err, code = require_system_admin()
    if err is not None:
        return err, code
    data = request.get_json(silent=True) or {}
    area_id = data.get("id") or None
    camera_id = (data.get("camera_id") or "").strip()
    name = (data.get("name") or "").strip()
    rule = (data.get("rule") or "ppe").strip()
    location_area_id = (data.get("location_area_id") or "").strip() or None
    new_id = cam_policies.save_area(
        area_id,
        camera_id=camera_id,
        name=name,
        bounds=data.get("bounds"),
        rule=rule,
        location_area_id=location_area_id,
        detection_areas=data.get("detection_areas"),
    )
    if data.get("set_active") and camera_id:
        cam_policies.set_active_area(camera_id, new_id)
    return jsonify({"ok": True, "id": new_id})


@cameras_bp.route("/api/camera-policies/areas/<area_id>", methods=["DELETE"])
def api_delete_area(area_id):
    err, code = require_system_admin()
    if err is not None:
        return err, code
    cam_policies.delete_area(area_id or "")
    return jsonify({"ok": True})


@cameras_bp.route("/camera-media/<camera_id>")
def serve_camera_media(camera_id):
    """Serve a camera's configured video file for All Cameras preview."""
    err, code = require_login()
    if err is not None:
        return err, code
    cam = cam_policies.get_camera(camera_id or "")
    if not cam:
        return jsonify({"error": "Not found"}), 404
    if not user_can_access_camera(camera_id):
        return jsonify({"error": "Forbidden"}), 403
    source = str(cam.get("source") or "")
    if not source.lower().endswith((".mp4", ".avi", ".webm", ".mov", ".mkv")):
        return jsonify({"error": "No video source configured"}), 404
    filepath = os.path.abspath(source)
    if not os.path.isfile(filepath):
        return jsonify({"error": "Video file not found"}), 404
    mime = video_mime_for_path(filepath)
    if not mime:
        return jsonify({"error": "Unsupported video format"}), 400
    return send_file(
        filepath,
        mimetype=mime,
        as_attachment=False,
        conditional=True,
        etag=False,
    )


@cameras_bp.route("/api/camera-policies/cameras/<camera_id>/preview-frame")
def api_camera_preview_frame(camera_id):
    """Grab a single JPEG frame from the camera source (for zone editor when browser preview fails)."""
    import cv2

    err, code = require_camera_setup()
    if err is not None:
        return err, code
    if not user_can_access_camera(camera_id):
        return jsonify({"error": "Forbidden"}), 403
    cam = cam_policies.get_camera(camera_id or "")
    if not cam:
        return jsonify({"error": "Not found"}), 404
    source = cam.get("source")
    if source is None or str(source).strip() == "":
        return jsonify({"error": "No video source configured"}), 404

    cap = None
    try:
        src = source
        if isinstance(src, str) and src.strip().isdigit():
            src = int(src.strip())
        src_str = str(src).strip()
        if src_str.lower().startswith(("rtsp://", "http://", "https://")):
            cap = open_ip_camera(src_str)
        else:
            cap = cv2.VideoCapture(src)
        if cap is None or not cap.isOpened():
            return jsonify({"error": "Could not open video source"}), 502
        ret, frame = cap.read()
        if not ret or frame is None:
            return jsonify({"error": "Could not read frame from source"}), 502
        ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
        if not ok:
            return jsonify({"error": "Failed to encode frame"}), 500
        return Response(buf.tobytes(), mimetype="image/jpeg")
    finally:
        if cap is not None:
            cap.release()
