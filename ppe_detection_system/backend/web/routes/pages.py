"""HTML page routes (dashboard, camera setup, location setup)."""
import os

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, RedirectResponse

from paths import FRONTEND_PAGES_DIR, FRONTEND_STATIC_DIR
from web.auth_helpers import (
    require_login_page,
    require_system_admin_page,
    require_user_management_page,
)

router = APIRouter(tags=["pages"])


def _send_frontend_page(filename):
    """Serve dashboard HTML with no-cache so JS updates apply after refresh."""
    response = FileResponse(os.path.join(FRONTEND_PAGES_DIR, filename))
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response


@router.get("/common.js")
def common_js():
    response = FileResponse(
        os.path.join(FRONTEND_STATIC_DIR, "js", "common.js"),
        media_type="application/javascript",
    )
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


@router.get("/dashboard")
def dashboard(request: Request):
    redirect_resp = require_login_page(request)
    if redirect_resp is not None:
        return redirect_resp
    return _send_frontend_page("ppe.html")


@router.get("/dashboard-v2")
def dashboard_v2_redirect(request: Request):
    """Legacy URL — redirect to /dashboard."""
    query = request.url.query
    dest = "/dashboard" + (f"?{query}" if query else "")
    return RedirectResponse(dest, status_code=301)


@router.get("/camera-setup")
def camera_setup_page(request: Request):
    redirect_resp = require_system_admin_page(request)
    if redirect_resp is not None:
        return redirect_resp
    return _send_frontend_page("camera_setup.html")


@router.get("/location-setup")
def location_setup_page(request: Request):
    redirect_resp = require_system_admin_page(request)
    if redirect_resp is not None:
        return redirect_resp
    return _send_frontend_page("location_setup.html")


@router.get("/user-management")
def user_management_page(request: Request):
    redirect_resp = require_user_management_page(request)
    if redirect_resp is not None:
        return redirect_resp
    return _send_frontend_page("user_management.html")
