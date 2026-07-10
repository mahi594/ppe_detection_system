"""Login, logout, and index redirect routes."""
import os
from urllib.parse import quote

from fastapi import APIRouter, Form, Request
from fastapi.responses import FileResponse, RedirectResponse

from paths import TEMPLATES_DIR
from services import users
from web.auth_helpers import (
    get_user_access,
    password_reset_required,
    require_login_allow_password_reset,
    require_set_password_page,
)

router = APIRouter(tags=["auth"])


def _safe_next_url(next_url):
    n = (next_url or "").strip()
    if n.startswith("/") and not n.startswith("//"):
        return n
    return None


@router.get("/")
def index(request: Request):
    if request.session.get("user"):
        access = get_user_access(request)
        if password_reset_required(access):
            return RedirectResponse("/set-password", status_code=302)
        return RedirectResponse("/dashboard-v2", status_code=302)
    return RedirectResponse("/login", status_code=302)


@router.get("/login")
def login_page_get(request: Request):
    """Always show the login form. Do not skip to the dashboard when a session exists."""
    if request.session.get("user"):
        access = get_user_access(request)
        if password_reset_required(access):
            return RedirectResponse("/set-password", status_code=302)
    return FileResponse(os.path.join(TEMPLATES_DIR, "login.html"))


@router.post("/login")
def login_page_post(
    request: Request,
    email: str = Form(""),
    username: str = Form(""),
    password: str = Form(""),
    next: str = Form(""),
):
    login_id = (email or username or "").strip()
    next_url = _safe_next_url(next)
    if not login_id:
        return FileResponse(os.path.join(TEMPLATES_DIR, "login.html"), status_code=400)
    user = users.authenticate(login_id, password)
    if not user:
        q = "error=invalid"
        if next_url:
            q += f"&next={quote(next_url, safe='')}"
        return RedirectResponse(f"/login?{q}", status_code=302)
    request.session["user"] = user
    if password_reset_required(user):
        return RedirectResponse("/set-password", status_code=302)
    if next_url:
        return RedirectResponse(next_url, status_code=302)
    return RedirectResponse("/dashboard-v2", status_code=302)


@router.get("/set-password")
def set_password_page_get(request: Request):
    redirect_resp = require_set_password_page(request)
    if redirect_resp is not None:
        return redirect_resp
    return FileResponse(os.path.join(TEMPLATES_DIR, "set_password.html"))


@router.post("/set-password")
def set_password_page_post(
    request: Request,
    current_password: str = Form(""),
    new_password: str = Form(""),
    confirm_password: str = Form(""),
):
    if not request.session.get("user"):
        return RedirectResponse("/login", status_code=302)
    access = get_user_access(request)
    if not password_reset_required(access):
        return RedirectResponse("/dashboard-v2", status_code=302)
    current = (current_password or "").strip()
    new = (new_password or "").strip()
    confirm = (confirm_password or "").strip()
    if not current or not new or not confirm:
        return RedirectResponse("/set-password?error=missing", status_code=302)
    if new != confirm:
        return RedirectResponse("/set-password?error=mismatch", status_code=302)
    login_id = access.get("email") or access.get("username") or ""
    try:
        updated = users.change_password(login_id, current, new, confirm)
    except ValueError as exc:
        msg = str(exc).lower()
        if "incorrect" in msg:
            return RedirectResponse("/set-password?error=invalid", status_code=302)
        if "confirmation" in msg or "do not match" in msg:
            return RedirectResponse("/set-password?error=mismatch", status_code=302)
        return RedirectResponse("/set-password?error=weak", status_code=302)
    request.session["user"] = updated
    return RedirectResponse("/dashboard-v2", status_code=302)


@router.post("/api/auth/set-password")
async def api_set_password(request: Request):
    err = require_login_allow_password_reset(request)
    if err is not None:
        return err
    from web.auth_helpers import parse_json

    data = await parse_json(request)
    access = get_user_access(request)
    if not password_reset_required(access):
        from fastapi.responses import JSONResponse

        return JSONResponse({"error": "Password reset not required"}, status_code=400)
    login_id = access.get("email") or access.get("username") or ""
    try:
        updated = users.change_password(
            login_id,
            data.get("current_password") or "",
            data.get("new_password") or "",
            data.get("confirm_password") or "",
        )
    except ValueError as exc:
        from fastapi.responses import JSONResponse

        return JSONResponse({"error": str(exc)}, status_code=400)
    request.session["user"] = updated
    return {"ok": True}


@router.get("/logout")
def logout(request: Request):
    request.session.pop("user", None)
    return RedirectResponse("/login", status_code=302)
