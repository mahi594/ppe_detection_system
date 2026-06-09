"""
Flask application factory for the PPE Violations Dashboard.

Run: python server.py
Then open http://127.0.0.1:5000
"""
import os

from flask import Flask

from services import camera_policies as cam_policies
from services import violations_log as vlog
from web.routes.auth import auth_bp
from web.routes.cameras import cameras_bp
from web.routes.locations import locations_bp
from web.routes.notifications import notifications_bp
from web.routes.pages import pages_bp
from web.routes.violations import violations_bp


def create_app():
    """Create and configure the Flask dashboard application."""
    app = Flask(__name__, static_folder=None)
    app.secret_key = os.environ.get("FLASK_SECRET_KEY", "ppe-dashboard-secret-change-in-production")

    app.register_blueprint(auth_bp)
    app.register_blueprint(pages_bp)
    app.register_blueprint(violations_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(cameras_bp)
    app.register_blueprint(locations_bp)

    return app


app = create_app()


def run_server(host="0.0.0.0", port=5000, debug=False):
    """Startup sync and run the development server."""
    cam_policies.sync_demo_cameras_from_config()
    sync_result = vlog.sync_violations_from_disk()
    if sync_result.get("imported") or sync_result.get("updated"):
        print(
            f"Synced violations from disk: imported={sync_result.get('imported', 0)}, "
            f"clips_updated={sync_result.get('updated', 0)}"
        )
    filled = vlog.backfill_violation_metadata()
    if filled:
        print(f"Updated violation labels for {filled} record(s).")
    print("PPE Violations Dashboard: http://127.0.0.1:5000 (login required)")
    app.run(host=host, port=port, debug=debug)
