"""Send one sample violation email using a REAL saved snapshot. Run: python backend/scripts/send_test_email.py"""
import os
import sys
from datetime import datetime

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
import backend._bootstrap  # noqa: F401

from services import email_alert


def _latest_real_snapshot(camera_id=None):
    try:
        from services import violations_log as vlog

        rows = vlog.get_all_violations()
        rows.sort(key=lambda r: (r.get("datetime") or "", r.get("image") or ""), reverse=True)
        for row in rows:
            if camera_id and (row.get("camera_id") or "").strip() != camera_id:
                continue
            name = (row.get("image") or "").strip()
            if not name:
                continue
            path = os.path.join(vlog.VIOLATIONS_DIR, name)
            if os.path.isfile(path) or vlog.get_violation_image_blob(name)[0]:
                return path, name, row
    except Exception:
        pass
    return None, None, None


def main():
    ok, msg = email_alert.verify_smtp_connection()
    print(msg)
    if not ok:
        return 1

    path, basename, row = _latest_real_snapshot("cam_c9edfff5")
    if not path and not basename:
        print(
            "No saved violation snapshot found for camera 2.\n"
            "Run backend/scripts/run_demo_cameras.py first and wait for a camera 2 violation."
        )
        return 1

    dt_str = (row or {}).get("datetime") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"Using real snapshot: {basename}")
    sent = email_alert.send_email_alert(
        path,
        image_basename=basename,
        violation_tags=["No Helmet", "No Vest"],
        location=(row or {}).get("location") or "main gate",
        datetime_str=dt_str,
        camera_name="camera 2",
        camera_id="cam_c9edfff5",
        area_names="zone 3",
    )
    return 0 if sent else 1


if __name__ == "__main__":
    raise SystemExit(main())
