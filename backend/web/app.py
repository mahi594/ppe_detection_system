"""
FastAPI application for the PPE Violations Dashboard.

Run: python server.py
Then open http://127.0.0.1:5000
"""
import os
from contextlib import asynccontextmanager

from paths import ENV_PATH
from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from services import camera_policies as cam_policies
from services import violations_log as vlog
from web.routes.auth import router as auth_router
from web.routes.cameras import router as cameras_router
from web.routes.locations import router as locations_router
from web.routes.pages import router as pages_router
from web.routes.users import router as users_router
from web.routes.violations import router as violations_router


def _startup_sync():
    try:
        from dotenv import load_dotenv
        load_dotenv(ENV_PATH)
    except ImportError:
        pass
    try:
        from services import email_alert

        smtp_ok, smtp_msg = email_alert.verify_smtp_connection()
        if smtp_ok:
            print(f"Welcome/assignment emails enabled: {smtp_msg}")
        else:
            print(f"WARNING: Welcome/assignment emails disabled — {smtp_msg}")
    except Exception as exc:
        print(f"WARNING: Could not verify SMTP for welcome emails: {exc}")
    cam_policies.sync_demo_cameras_from_config()
    result = vlog.run_startup_maintenance()
    if result.get("imported") or result.get("updated"):
        print(
            f"Synced violations from disk: imported={result.get('imported', 0)}, "
            f"clips_updated={result.get('updated', 0)}"
        )
    filled = result.get("metadata_filled") or 0
    if filled:
        print(f"Updated violation labels for {filled} record(s).")
    cam_filled = result.get("camera_ids_filled") or 0
    if cam_filled:
        print(f"Backfilled camera_id for {cam_filled} record(s).")
    zone_filled = result.get("zone_filled") or 0
    if zone_filled:
        print(f"Backfilled zone metadata for {zone_filled} record(s).")


@asynccontextmanager
async def lifespan(app: FastAPI):
    _startup_sync()
    yield
    try:
        from services import alert_escalation

        alert_escalation.request_shutdown()
    except Exception:
        pass


def create_app():
    """Create and configure the FastAPI dashboard application."""
    application = FastAPI(title="PPE Violations Dashboard", lifespan=lifespan)
    secret = os.environ.get("FLASK_SECRET_KEY", "ppe-dashboard-secret-change-in-production")
    # Session cookie expires when the browser is closed (not persisted for days).
    application.add_middleware(SessionMiddleware, secret_key=secret, max_age=None)

    application.include_router(auth_router)
    application.include_router(pages_router)
    application.include_router(violations_router)
    application.include_router(cameras_router)
    application.include_router(locations_router)
    application.include_router(users_router)

    return application


app = create_app()


def run_server(host="0.0.0.0", port=5000):
    """Startup sync and run the development server."""
    import uvicorn

    print("PPE Violations Dashboard: http://127.0.0.1:5000 (login required)")
    uvicorn.run(
        app,
        host=host,
        port=port,
        log_level="info",
        timeout_graceful_shutdown=3,
    )
