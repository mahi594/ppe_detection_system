"""Login, logout, and index redirect routes."""
from flask import Blueprint, redirect, request, send_from_directory, session, url_for

from services import users
from paths import TEMPLATES_DIR

auth_bp = Blueprint("auth", __name__)


def _safe_next_url(next_url):
    n = (next_url or "").strip()
    if n.startswith("/") and not n.startswith("//"):
        return n
    return None


@auth_bp.route("/")
def index():
    if session.get("user"):
        return redirect(url_for("pages.dashboard_v2"))
    return redirect(url_for("auth.login_page"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login_page():
    if request.method == "GET":
        if session.get("user"):
            next_url = _safe_next_url(request.args.get("next"))
            if next_url:
                return redirect(next_url)
            return redirect(url_for("pages.dashboard_v2"))
        return send_from_directory(TEMPLATES_DIR, "login.html")
    login_id = (request.form.get("email") or request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    next_url = _safe_next_url(request.form.get("next"))
    if not login_id:
        return send_from_directory(TEMPLATES_DIR, "login.html"), 400
    user = users.authenticate(login_id, password)
    if not user:
        return redirect(url_for("auth.login_page", error="invalid", next=next_url or None))
    session["user"] = user
    if next_url:
        return redirect(next_url)
    return redirect(url_for("pages.dashboard_v2"))


@auth_bp.route("/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("auth.login_page"))
