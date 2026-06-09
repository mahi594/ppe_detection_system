"""HTML page routes (dashboard, camera setup, location setup)."""
from flask import Blueprint, redirect, send_from_directory, session, url_for

from paths import TEMPLATES_DIR
from web.auth_helpers import require_admin

pages_bp = Blueprint("pages", __name__)


@pages_bp.route("/dashboard")
def dashboard():
    if not session.get("user"):
        return redirect(url_for("auth.login_page"))
    return send_from_directory(TEMPLATES_DIR, "dashboard.html")


@pages_bp.route("/dashboard-v2")
def dashboard_v2():
    if not session.get("user"):
        return redirect(url_for("auth.login_page"))
    return send_from_directory(TEMPLATES_DIR, "ppe.html")


@pages_bp.route("/camera-setup")
def camera_setup_page():
    if not session.get("user"):
        return redirect(url_for("auth.login_page"))
    err, _code = require_admin()
    if err is not None:
        return redirect(url_for("pages.dashboard_v2"))
    return send_from_directory(TEMPLATES_DIR, "camera_setup.html")


@pages_bp.route("/location-setup")
def location_setup_page():
    if not session.get("user"):
        return redirect(url_for("auth.login_page"))
    err, _code = require_admin()
    if err is not None:
        return redirect(url_for("pages.dashboard_v2"))
    return send_from_directory(TEMPLATES_DIR, "location_setup.html")
