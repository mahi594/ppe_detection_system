"""Camera policies, areas, and camera media API routes."""
import os

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse

from detection.video_source import open_ip_camera
from services import camera_policies as cam_policies
from services.camera_stream_hub import get_hub, release_hub
from services.user_scope import filter_cameras
from web.auth_helpers import (
    get_user_access,
    parse_json,
    require_camera_setup,
    require_login,
    require_system_admin,
    user_can_access_camera,
)
from web.media_helpers import video_mime_for_path

router = APIRouter(tags=["cameras"])


def _is_webcam_source(source):
    if isinstance(source, (int, float)):
        return int(source) >= 0
    return isinstance(source, str) and str(source).strip().isdigit()


def _is_localhost(request: Request) -> bool:
    host = (request.client.host if request.client else "") or ""
    if host in ("127.0.0.1", "::1", "testclient"):
        return True
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    return forwarded in ("127.0.0.1", "::1")


def _stream_camera_or_404(camera_id: str):
    cam = cam_policies.get_camera(camera_id or "")
    if not cam:
        return None, JSONResponse({"error": "Not found"}, status_code=404)
    source = cam.get("source")
    if not _is_stream_source(source):
        return None, JSONResponse(
            {"error": "Live stream is only for RTSP/HTTP URLs or webcam index"},
            status_code=404,
        )
    return (cam, source), None


def _mjpeg_hub_response(camera_id: str, source, quality: int = 78):
    """MJPEG stream from one shared physical capture (webcam-safe on Windows)."""
    import cv2
    import time

    hub = get_hub(camera_id, source, _open_camera_capture)
    boundary = "frame"

    def generate():
        try:
            idle = 0
            while True:
                ret, frame = hub.read_latest()
                if not ret or frame is None:
                    idle += 1
                    if idle > 180:
                        break
                    time.sleep(0.04)
                    continue
                idle = 0
                ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
                if not ok:
                    continue
                chunk = buf.tobytes()
                yield (
                    f"--{boundary}\r\n"
                    f"Content-Type: image/jpeg\r\n"
                    f"Content-Length: {len(chunk)}\r\n\r\n"
                ).encode("utf-8") + chunk + b"\r\n"
                time.sleep(0.04)
        finally:
            release_hub(camera_id, source)

    return StreamingResponse(
        generate(),
        media_type=f"multipart/x-mixed-replace; boundary={boundary}",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Connection": "close",
        },
    )


def _is_stream_source(source):
    """True for RTSP/HTTP streams and webcam index — not video files."""
    if source is None:
        return False
    if isinstance(source, (int, float)):
        return int(source) >= 0
    src = str(source).strip()
    if not src or src.lower() == "virtual":
        return False
    if src.isdigit():
        return True
    lower = src.lower()
    if lower.startswith(("rtsp://", "http://", "https://")):
        return True
    return False


def _open_camera_capture(source):
    """Open OpenCV or MJPEG reader for a camera source."""
    import sys

    import cv2

    if source is None:
        return None
    if isinstance(source, str):
        stripped = source.strip()
        if stripped == "":
            return None
        if stripped.isdigit():
            source = int(stripped)
    elif isinstance(source, (int, float)):
        source = int(source)
    else:
        src_str = str(source).strip()
        if not src_str:
            return None
        if src_str.lower().startswith(("rtsp://", "http://", "https://")):
            return open_ip_camera(src_str)
        if src_str.isdigit():
            source = int(src_str)
        else:
            return cv2.VideoCapture(src_str)

    if isinstance(source, int):
        if sys.platform == "win32":
            cap = cv2.VideoCapture(source, cv2.CAP_DSHOW)
            if _capture_is_open(cap):
                ret, frame = cap.read()
                if ret and frame is not None:
                    return cap
                cap.release()
        cap = cv2.VideoCapture(source)
        return cap if _capture_is_open(cap) else None

    src_str = str(source).strip()
    if src_str.lower().startswith(("rtsp://", "http://", "https://")):
        return open_ip_camera(src_str)
    return cv2.VideoCapture(source)


def _capture_is_open(cap):
    if cap is None:
        return False
    is_open = getattr(cap, "isOpened", None)
    if callable(is_open):
        return bool(is_open())
    return True


@router.get("/api/camera-policies/rule-types")
def api_rule_types(request: Request):
    err = require_camera_setup(request)
    if err is not None:
        return err
    return cam_policies.get_rule_types()


@router.get("/api/camera-policies/cameras")
def api_cameras_get(request: Request):
    err = require_login(request)
    if err is not None:
        return err
    access = get_user_access(request)
    return filter_cameras(cam_policies.get_cameras(), access)


@router.post("/api/camera-policies/cameras")
async def api_cameras_post(request: Request):
    err = require_login(request)
    if err is not None:
        return err
    data = await parse_json(request)
    cam_id = (data.get("id") or data.get("camera_id") or "").strip() or None
    access = get_user_access(request)

    if data.get("clear_all_camera_details"):
        err = require_system_admin(request)
        if err is not None:
            return err
        return {"ok": True, "cleared": cam_policies.reset_all_cameras_detail()}

    if data.get("clear_camera_detail"):
        if not access.get("can_hide_violations"):
            return JSONResponse({"error": "Not permitted"}, status_code=403)
        if not cam_id:
            return JSONResponse({"error": "Camera id is required"}, status_code=400)
        if not user_can_access_camera(request, cam_id):
            return JSONResponse({"error": "Camera not in your scope"}, status_code=403)
        result = cam_policies.reset_violations_history(cam_id)
        if not result:
            return JSONResponse({"error": "Camera not found"}, status_code=404)
        return {"ok": True, **result}

    hide_image = (data.get("hide_violation_image") or "").strip()
    if data.get("hide_violation") and hide_image:
        if not access.get("can_hide_violations"):
            return JSONResponse({"error": "Not permitted"}, status_code=403)
        if not cam_id:
            return JSONResponse({"error": "Camera id is required"}, status_code=400)
        if not user_can_access_camera(request, cam_id):
            return JSONResponse({"error": "Camera not in your scope"}, status_code=403)
        if not cam_policies.hide_violation_snapshot(cam_id, hide_image):
            return JSONResponse({"error": "Camera not found"}, status_code=404)
        cam = cam_policies.get_camera(cam_id)
        return {
            "ok": True,
            "hidden_violation_images": (cam or {}).get("hidden_violation_images") or [],
        }

    err = require_system_admin(request)
    if err is not None:
        return err

    email_alerts = data.get("email_alerts") if "email_alerts" in data else None
    name = (data.get("name") or "").strip()
    if (
        cam_id
        and not name
        and "name" not in data
        and "source" not in data
        and "location_name" not in data
    ):
        return JSONResponse({"error": "Nothing to save"}, status_code=400)
    source = data.get("source", 0) if "source" in data else None
    location_name = (data.get("location_name") or "").strip() if "location_name" in data else None
    if cam_id and source is None and location_name is None and not name:
        return JSONResponse({"error": "Nothing to save"}, status_code=400)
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
            return JSONResponse({
                "error": f"Video file not found: {source}. Check the path and filename (e.g. sample_video3.mp4).",
            }, status_code=400)
    try:
        new_id, violations_reset = cam_policies.save_camera(
            cam_id,
            name=name,
            source=source,
            location_name=location_name,
            email_alerts=email_alerts,
        )
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    from services import live_sync
    live_sync.bump_revision("camera-save")
    return {"ok": True, "id": new_id, "violations_reset": violations_reset}


@router.get("/api/camera-policies/hierarchy")
def api_hierarchy(request: Request):
    err = require_login(request)
    if err is not None:
        return err
    return cam_policies.get_hierarchy_tree()


@router.post("/api/camera-policies/cameras/{camera_id}/zone-assignment")
async def api_camera_zone_assignment(request: Request, camera_id: str):
    err = require_camera_setup(request, camera_id)
    if err is not None:
        return err
    data = await parse_json(request)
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
        return JSONResponse({"error": str(e)}, status_code=400)
    from services import live_sync
    live_sync.bump_revision("camera-zone")
    return {"ok": True, "zone": zone}


@router.post("/api/camera-policies/cameras/{camera_id}/configuration")
async def api_save_camera_configuration(request: Request, camera_id: str):
    err = require_camera_setup(request, camera_id)
    if err is not None:
        return err
    data = await parse_json(request)
    source = data.get("source") if "source" in data else None
    if source is not None and isinstance(source, str) and source.strip():
        src = source.strip()
        if src.lower().endswith(cam_policies.VIDEO_EXTENSIONS) and not src.lower().startswith(
            ("http://", "https://", "rtsp://")
        ):
            probe = {"source": source}
            if not cam_policies.camera_has_video_source(probe):
                return JSONResponse({
                    "error": f"Video file not found: {source}. Check the path and filename.",
                }, status_code=400)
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
        return JSONResponse({"error": str(e)}, status_code=400)
    except Exception as e:
        return JSONResponse({"error": str(e) or "Save failed"}, status_code=500)
    from services import live_sync
    live_sync.bump_revision("camera-configuration")
    return {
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
    }


@router.get("/api/camera-policies/cameras/{camera_id}/detection-zone")
def api_camera_detection_zone(request: Request, camera_id: str):
    err = require_login(request)
    if err is not None:
        return err
    areas = cam_policies.get_detection_areas_for_ui(camera_id or "")
    return {"zone": areas[0] if areas else None, "zones": areas}


@router.get("/api/email-alert/status")
def api_email_alert_status(request: Request):
    err = require_login(request)
    if err is not None:
        return err
    from services import email_alert
    return {
        "configured": email_alert.is_email_configured(),
        "filter_label": email_alert.email_alert_camera_filter_label(),
    }


@router.get("/api/camera-policies/cameras/{camera_id}/detail-violations")
def api_camera_detail_violations(request: Request, camera_id: str):
    err = require_login(request)
    if err is not None:
        return err
    if not user_can_access_camera(request, camera_id):
        return JSONResponse({"error": "Forbidden"}, status_code=403)
    cam = cam_policies.get_camera(camera_id or "")
    return {
        "violations": cam_policies.get_camera_detail_violations(camera_id or ""),
        "camera_id": camera_id,
        "location": (cam or {}).get("location_name") or "",
        "hidden_count": len((cam or {}).get("hidden_violation_images") or []),
        "detail_violations_since": (cam or {}).get("detail_violations_since") or "",
    }


@router.delete("/api/camera-policies/cameras/{camera_id}")
def api_delete_camera(request: Request, camera_id: str):
    err = require_system_admin(request)
    if err is not None:
        return err
    cam_policies.delete_camera(camera_id or "")
    from services import live_sync
    live_sync.bump_revision("camera-delete")
    return {"ok": True}


@router.get("/api/camera-policies/cameras/{camera_id}/areas")
def api_camera_areas(request: Request, camera_id: str):
    err = require_camera_setup(request, camera_id)
    if err is not None:
        return err
    return cam_policies.get_areas(camera_id or "")


@router.get("/camera-media/{camera_id}")
def serve_camera_media(request: Request, camera_id: str):
    err = require_login(request)
    if err is not None:
        return err
    cam = cam_policies.get_camera(camera_id or "")
    if not cam:
        return JSONResponse({"error": "Not found"}, status_code=404)
    if not user_can_access_camera(request, camera_id):
        return JSONResponse({"error": "Forbidden"}, status_code=403)
    source = str(cam.get("source") or "")
    if not source.lower().endswith((".mp4", ".avi", ".webm", ".mov", ".mkv")):
        return JSONResponse({"error": "No video source configured"}, status_code=404)
    filepath = os.path.abspath(source)
    if not os.path.isfile(filepath):
        return JSONResponse({"error": "Video file not found"}, status_code=404)
    mime = video_mime_for_path(filepath)
    if not mime:
        return JSONResponse({"error": "Unsupported video format"}, status_code=400)
    return FileResponse(filepath, media_type=mime, filename=os.path.basename(filepath))


@router.get("/api/camera-policies/cameras/{camera_id}/preview-frame")
def api_camera_preview_frame(request: Request, camera_id: str):
    import cv2

    err = require_camera_setup(request)
    if err is not None:
        return err
    if not user_can_access_camera(request, camera_id):
        return JSONResponse({"error": "Forbidden"}, status_code=403)
    cam = cam_policies.get_camera(camera_id or "")
    if not cam:
        return JSONResponse({"error": "Not found"}, status_code=404)
    source = cam.get("source")
    if source is None or str(source).strip() == "":
        return JSONResponse({"error": "No video source configured"}, status_code=404)

    cap = None
    try:
        cap = _open_camera_capture(source)
        if not _capture_is_open(cap):
            return JSONResponse({"error": "Could not open video source"}, status_code=502)
        ret, frame = cap.read()
        if not ret or frame is None:
            return JSONResponse({"error": "Could not read frame from source"}, status_code=502)
        ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
        if not ok:
            return JSONResponse({"error": "Failed to encode frame"}, status_code=500)
        return Response(content=buf.tobytes(), media_type="image/jpeg")
    finally:
        if cap is not None:
            cap.release()


@router.get("/api/camera-policies/cameras/{camera_id}/detection-feed")
def api_camera_detection_feed(request: Request, camera_id: str):
    """Localhost MJPEG feed for run_demo_cameras.py (shares one webcam with dashboard)."""
    if not _is_localhost(request):
        return JSONResponse({"error": "Forbidden"}, status_code=403)
    payload, err = _stream_camera_or_404(camera_id)
    if err is not None:
        return err
    _cam, source = payload
    if not _is_webcam_source(source):
        return JSONResponse(
            {"error": "Detection feed is for local webcam sources only"},
            status_code=404,
        )
    return _mjpeg_hub_response(camera_id, source, quality=85)


@router.get("/api/camera-policies/cameras/{camera_id}/live-stream")
def api_camera_live_stream(request: Request, camera_id: str):
    """MJPEG proxy so RTSP/webcam streams can play in the browser."""
    local_client = _is_localhost(request)
    if not local_client:
        err = require_login(request)
        if err is not None:
            return err
        if not user_can_access_camera(request, camera_id):
            return JSONResponse({"error": "Forbidden"}, status_code=403)
    payload, err = _stream_camera_or_404(camera_id)
    if err is not None:
        return err
    _cam, source = payload
    if _is_webcam_source(source):
        return _mjpeg_hub_response(camera_id, source, quality=78)

    import cv2
    import time

    cap = _open_camera_capture(source)
    if not _capture_is_open(cap):
        return JSONResponse({"error": "Could not open video source"}, status_code=502)

    boundary = "frame"

    def generate():
        try:
            misses = 0
            while True:
                ret, frame = cap.read()
                if not ret or frame is None:
                    misses += 1
                    if misses > 60:
                        break
                    time.sleep(0.15)
                    continue
                misses = 0
                ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 78])
                if not ok:
                    continue
                chunk = buf.tobytes()
                yield (
                    f"--{boundary}\r\n"
                    f"Content-Type: image/jpeg\r\n"
                    f"Content-Length: {len(chunk)}\r\n\r\n"
                ).encode("utf-8") + chunk + b"\r\n"
                time.sleep(0.04)
        finally:
            try:
                cap.release()
            except Exception:
                pass

    return StreamingResponse(
        generate(),
        media_type=f"multipart/x-mixed-replace; boundary={boundary}",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Connection": "close",
        },
    )
