"""Shared auth helpers for dashboard routes (FastAPI / Starlette)."""
from urllib.parse import quote

from fastapi.responses import JSONResponse, RedirectResponse
from starlette.requests import Request

from services.user_scope import (
    ROLE_SYSTEM_ADMIN,
    camera_allowed,
    resolve_user_access,
)


def get_user_access(request: Request, refresh: bool = False):
    """Return resolved access dict for the logged-in user.

    When refresh=True, re-load from the user store so admin edits / deactivations
    take effect without requiring a manual logout.
    """
    u = request.session.get("user")
    if not u:
        return None
    if refresh:
        from services import users as users_svc

        access = users_svc.reload_access_from_db(u)
        if access is None:
            request.session.pop("user", None)
            return None
        request.session["user"] = access
        return access
    if u.get("can_manage_users") is not None:
        return u
    access = resolve_user_access(u)
    request.session["user"] = access
    return access


def password_reset_required(access):
    return bool(access and access.get("must_reset_password"))


def require_login(request: Request):
    if not request.session.get("user"):
        return JSONResponse({"error": "Not logged in"}, status_code=401)
    access = get_user_access(request)
    if password_reset_required(access):
        return JSONResponse(
            {"error": "Password reset required", "must_reset_password": True},
            status_code=403,
        )
    return None


def require_login_allow_password_reset(request: Request):
    if not request.session.get("user"):
        return JSONResponse({"error": "Not logged in"}, status_code=401)
    return None


def user_can_access_camera(request: Request, camera_id):
    return camera_allowed(get_user_access(request), camera_id)


def require_system_admin(request: Request):
    err = require_login(request)
    if err is not None:
        return err
    access = get_user_access(request)
    if (access.get("role") or "") != ROLE_SYSTEM_ADMIN:
        return JSONResponse({"error": "System admin only"}, status_code=403)
    return None


def require_admin(request: Request):
    """Backward-compatible alias for system admin."""
    return require_system_admin(request)


def require_user_management(request: Request):
    err = require_login(request)
    if err is not None:
        return err
    access = get_user_access(request)
    if not access.get("can_manage_users"):
        return JSONResponse({"error": "Forbidden"}, status_code=403)
    return None


def require_camera_setup(request: Request, camera_id=None):
    err = require_login(request)
    if err is not None:
        return err
    access = get_user_access(request)
    if not access.get("can_manage_camera_setup"):
        return JSONResponse({"error": "Camera setup not permitted for your role"}, status_code=403)
    if camera_id and not user_can_access_camera(request, camera_id):
        return JSONResponse({"error": "Camera not in your scope"}, status_code=403)
    return None


def require_violation_delete(request: Request):
    err = require_login(request)
    if err is not None:
        return err
    access = get_user_access(request)
    if not access.get("can_delete_violations"):
        return JSONResponse({"error": "Delete not permitted for your role"}, status_code=403)
    return None


def _login_redirect_url(request: Request) -> str:
    path = request.url.path or "/"
    query = request.url.query
    next_path = f"{path}?{query}" if query else path
    return f"/login?next={quote(next_path, safe='')}"


def require_login_page(request: Request):
    if not request.session.get("user"):
        return RedirectResponse(_login_redirect_url(request), status_code=302)
    access = get_user_access(request)
    path = (request.url.path or "").rstrip("/") or "/"
    if password_reset_required(access) and path != "/set-password":
        return RedirectResponse("/set-password", status_code=302)
    return None


def require_set_password_page(request: Request):
    if not request.session.get("user"):
        return RedirectResponse("/login", status_code=302)
    access = get_user_access(request)
    if not password_reset_required(access):
        return RedirectResponse("/dashboard", status_code=302)
    return None


def require_system_admin_page(request: Request):
    redirect_resp = require_login_page(request)
    if redirect_resp is not None:
        return redirect_resp
    if require_system_admin(request) is not None:
        return RedirectResponse("/dashboard", status_code=302)
    return None


def require_user_management_page(request: Request):
    redirect_resp = require_login_page(request)
    if redirect_resp is not None:
        return redirect_resp
    access = get_user_access(request)
    if not access or not access.get("can_manage_users"):
        return RedirectResponse("/dashboard", status_code=302)
    return None


async def parse_json(request: Request) -> dict:
    try:
        data = await request.json()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}
