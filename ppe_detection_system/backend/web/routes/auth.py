"""Login, logout, and index redirect routes."""
import os
from urllib.parse import quote

from fastapi import APIRouter, Form, Request
from fastapi.responses import FileResponse, RedirectResponse

from paths import TEMPLATES_DIR
from services import users

router = APIRouter(tags=["auth"])


def _safe_next_url(next_url):
    n = (next_url or "").strip()
    if n.startswith("/") and not n.startswith("//"):
        return n
    return None


@router.get("/")
def index(request: Request):
    if request.session.get("user"):
        return RedirectResponse("/dashboard-v2", status_code=302)
    return RedirectResponse("/login", status_code=302)


@router.get("/login")
def login_page_get(request: Request):
    if request.session.get("user"):
        next_url = _safe_next_url(request.query_params.get("next"))
        if next_url:
            return RedirectResponse(next_url, status_code=302)
        return RedirectResponse("/dashboard-v2", status_code=302)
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
    if next_url:
        return RedirectResponse(next_url, status_code=302)
    return RedirectResponse("/dashboard-v2", status_code=302)


@router.get("/logout")
def logout(request: Request):
    request.session.pop("user", None)
    return RedirectResponse("/login", status_code=302)
