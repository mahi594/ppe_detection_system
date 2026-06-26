"""HTML page routes (dashboard, camera setup, location setup)."""
from flask import Blueprint, send_from_directory

from paths import TEMPLATES_DIR
from web.auth_helpers import (
    require_login_page,
    require_system_admin_page,
    require_user_management_page,
)

pages_bp = Blueprint("pages", __name__)


def _send_frontend_page(filename):
    """Serve dashboard HTML with no-cache so JS updates apply after refresh."""
    response = send_from_directory(TEMPLATES_DIR, filename)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response


@pages_bp.route("/common.js")
def common_js():
    response = send_from_directory(TEMPLATES_DIR, "common.js", mimetype="application/javascript")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


@pages_bp.route("/dashboard")
def dashboard():
    redirect_resp = require_login_page()
    if redirect_resp is not None:
        return redirect_resp
    return _send_frontend_page("dashboard.html")


@pages_bp.route("/dashboard-v2")
def dashboard_v2():
    redirect_resp = require_login_page()
    if redirect_resp is not None:
        return redirect_resp
    return _send_frontend_page("ppe.html")


@pages_bp.route("/camera-setup")
def camera_setup_page():
    redirect_resp = require_system_admin_page()
    if redirect_resp is not None:
        return redirect_resp
    return _send_frontend_page("camera_setup.html")


@pages_bp.route("/location-setup")
def location_setup_page():
    redirect_resp = require_system_admin_page()
    if redirect_resp is not None:
        return redirect_resp
    return _send_frontend_page("location_setup.html")


@pages_bp.route("/user-management")
def user_management_page():
    redirect_resp = require_user_management_page()
    if redirect_resp is not None:
        return redirect_resp
    return _send_frontend_page("user_management.html")
