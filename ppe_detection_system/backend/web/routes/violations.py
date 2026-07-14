"""Violations API, KPIs, and media serving routes."""
import os
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response

from services import alert_escalation
from services import alert_escalation_store as escalation_store
from services import saved_filters as saved_filters_svc
from services import violations_log as vlog
from web.auth_helpers import (
    get_user_access,
    parse_json,
    require_login,
    require_violation_delete,
)
from web.media_helpers import video_mime_for_path

router = APIRouter(tags=["violations"])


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


def _saved_filter_user_key(access):
    return saved_filters_svc._user_key(
        (access.get("email") or "").strip(),
        (access.get("username") or "").strip(),
    )


@router.get("/api/me")
def api_me(request: Request):
    access = get_user_access(request, refresh=True)
    if not access:
        return JSONResponse({"error": "Not logged in"}, status_code=401)
    return access


@router.get("/api/live-sync")
def api_live_sync(request: Request):
    """
    Lightweight heartbeat for open pages:
    - 401 when session expired / user deactivated
    - config revision so clients reload after admin saves
    """
    from services import live_sync

    access = get_user_access(request, refresh=True)
    if not access:
        return JSONResponse({"error": "Not logged in", "session": "expired"}, status_code=401)
    snap = live_sync.snapshot()
    return {
        "ok": True,
        "revision": snap["revision"],
        "updated_at": snap["updated_at"],
        "user_id": access.get("id") or "",
        "role": access.get("role") or "",
        "must_reset_password": bool(access.get("must_reset_password")),
    }


@router.get("/api/kpis")
def api_kpis(request: Request):
    err = require_login(request)
    if err is not None:
        return err
    return vlog.get_kpis(access=get_user_access(request))


@router.get("/api/process-categories")
def api_process_categories(request: Request):
    err = require_login(request)
    if err is not None:
        return err
    return vlog.get_process_category_choices()


@router.get("/api/violations")
def api_violations(request: Request):
    err = require_login(request)
    if err is not None:
        return err
    return vlog.get_all_violations(access=get_user_access(request))


@router.get("/api/violation/{violation_id}")
def api_violation_detail(request: Request, violation_id: str):
    err = require_login(request)
    if err is not None:
        return err
    payload = _violation_detail_payload(violation_id, get_user_access(request))
    if not payload:
        return JSONResponse({"error": "Violation not found"}, status_code=404)
    return payload


@router.post("/api/violations/delete")
async def api_delete_violations(request: Request):
    err = require_violation_delete(request)
    if err is not None:
        return err
    data = await parse_json(request)
    images = list(data.get("images") or [])
    single = (data.get("image") or "").strip()
    if single:
        images.insert(0, single)
    images = [str(img).strip() for img in images if str(img).strip()]
    if not images:
        return JSONResponse({"error": "Provide 'image' or 'images'"}, status_code=400)
    deleted = vlog.delete_violations_by_images(images, access=get_user_access(request))
    return {"ok": True, "deleted": deleted, "requested": len(images)}


@router.get("/api/saved-filters")
def api_list_saved_filters(request: Request):
    err = require_login(request)
    if err is not None:
        return err
    access = get_user_access(request)
    return {
        "filters": saved_filters_svc.list_filters(
            access.get("email") or "",
            access.get("username") or "",
        ),
        "user_key": _saved_filter_user_key(access),
    }


@router.post("/api/saved-filters")
async def api_create_saved_filter(request: Request):
    err = require_login(request)
    if err is not None:
        return err
    access = get_user_access(request)
    data = await parse_json(request)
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
        return JSONResponse({"error": str(exc)}, status_code=400)
    return {"ok": True, "filter": entry}


@router.delete("/api/saved-filters/{filter_id}")
def api_delete_saved_filter(request: Request, filter_id: str):
    err = require_login(request)
    if err is not None:
        return err
    access = get_user_access(request)
    if not saved_filters_svc.delete_filter(
        access.get("email") or "",
        filter_id,
        username=access.get("username") or "",
    ):
        return JSONResponse({"error": "Saved filter not found"}, status_code=404)
    return {"ok": True}


@router.get("/escalation/ack/{token}")
def escalation_ack_page(request: Request, token: str):
    """Legacy email link — acknowledge then open violation lookup in the dashboard."""
    info = escalation_store.resolve_token(token)
    escalation_store.acknowledge_by_token(token)
    if info:
        esc = info.get("escalation") or {}
        url = alert_escalation.violation_lookup_url(
            esc.get("violation_id") or "",
            esc.get("image_basename") or "",
        )
        if not request.session.get("user"):
            return RedirectResponse(f"/login?next={quote(url, safe='')}", status_code=302)
        return RedirectResponse(url, status_code=302)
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
<p style="margin-top:1rem"><a href="/dashboard">Open dashboard</a></p>
</div></body></html>"""
    return HTMLResponse(html)


@router.post("/api/escalation/ack-by-token/{token}")
def api_escalation_ack_by_token(request: Request, token: str):
    access = get_user_access(request)
    if not access:
        return JSONResponse({"error": "Login required"}, status_code=401)
    ok, rec, message = escalation_store.acknowledge_by_token(token)
    if not ok:
        return JSONResponse({"error": message}, status_code=400)
    return {
        "ok": True,
        "message": message,
        "summary": escalation_store.escalation_summary(rec) if rec else None,
    }


@router.get("/api/escalation/status")
def api_escalation_status(request: Request):
    err = require_login(request)
    if err is not None:
        return err
    access = get_user_access(request)
    image = (request.query_params.get("image") or "").strip()
    rec = escalation_store.find_active_by_image(image)
    if not rec:
        return {"active": False, "can_ack": False}
    level = alert_escalation.user_escalation_level_for_camera(access, rec.get("camera_id"))
    return {
        "active": rec.get("status") == "active",
        "can_ack": level > 0 and rec.get("status") == "active",
        "user_level": level,
        "summary": escalation_store.escalation_summary(rec),
    }


@router.post("/api/escalation/ack")
async def api_escalation_ack(request: Request):
    err = require_login(request)
    if err is not None:
        return err
    access = get_user_access(request)
    data = await parse_json(request)
    image = (data.get("image") or data.get("image_basename") or "").strip()
    ok, result = alert_escalation.acknowledge_from_dashboard(access, image)
    if not ok:
        msg = result if isinstance(result, str) else "Could not acknowledge alert."
        return JSONResponse({"error": msg}, status_code=400)
    return {
        "ok": True,
        "summary": escalation_store.escalation_summary(result),
    }


@router.get("/violations/{filename:path}")
def serve_violation_file(request: Request, filename: str):
    err = require_login(request)
    if err is not None:
        return err
    access = get_user_access(request)
    violation = vlog.get_violation_by_file(filename)
    if not violation:
        return JSONResponse({"error": "Not found"}, status_code=404)
    if not vlog.violation_access_allowed(violation, access=access):
        return JSONResponse({"error": "Forbidden"}, status_code=403)
    if (violation.get("image") or "") == filename:
        blob, mime_type = vlog.get_violation_image_blob(filename)
        if blob:
            return Response(content=blob, media_type=mime_type or "image/jpeg")
        filepath = os.path.join(vlog.VIOLATIONS_DIR, filename)
        if os.path.isfile(filepath):
            return FileResponse(filepath, media_type=mime_type or "image/jpeg", filename=filename)
        return JSONResponse({"error": "Image not found"}, status_code=404)

    if (violation.get("image_raw") or "") == filename:
        blob, mime_type = vlog.get_violation_raw_image_blob(filename)
        if blob:
            return Response(content=blob, media_type=mime_type or "image/jpeg")
        filepath = os.path.join(vlog.VIOLATIONS_DIR, filename)
        if os.path.isfile(filepath):
            return FileResponse(filepath, media_type="image/jpeg", filename=filename)
        return JSONResponse({"error": "Image not found"}, status_code=404)

    filepath = os.path.join(vlog.VIOLATIONS_DIR, filename)
    if not os.path.isfile(filepath):
        return JSONResponse({"error": "Not found"}, status_code=404)

    mime = video_mime_for_path(filename)
    if mime:
        return FileResponse(filepath, media_type=mime, filename=filename)
    return JSONResponse({"error": "Unsupported file type"}, status_code=400)
