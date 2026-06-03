"""
Run PPE detection for cameras registered in Camera Setup (camera_policies.json).

Run (with server.py already running in another terminal):
    python run_demo_cameras.py

Uses whatever cameras you saved in Camera Setup — does NOT re-add cameras you deleted.
On a fresh install with no cameras, seeds once from config.py DEMO_CAMERAS.
"""
import multiprocessing as mp
import os

import camera_policies as cam_policies


def _process_camera_worker(cam):
    """Process one camera video in a separate process."""
    from ultralytics import YOLO
    from app import main

    src = cam.get("source")
    loc = (cam.get("location_name") or "").strip()
    name = (cam.get("name") or "Camera").strip()
    if not src:
        print(f"[{name}] SKIP: no source path configured.")
        return False
    if not os.path.isfile(str(src)):
        print(f"[{name}] SKIP: video not found at {src}")
        return False

    cam_id = (cam.get("id") or "").strip()
    print(f"[{name}] Starting | Location: {loc} | Camera ID: {cam_id or 'n/a'}")
    model = YOLO("models/best.pt")
    ok = main(
        source=src,
        location_name=loc,
        camera_id=cam_id or None,
        show_gui=False,
        model=model,
    )
    print(f"[{name}] Finished.")
    return ok is not False


def get_cameras_to_run():
    """Cameras from Camera Setup that have a playable video file on disk."""
    registered = cam_policies.get_cameras()
    if not registered:
        print("No cameras in Camera Setup — seeding once from config.py DEMO_CAMERAS...")
        cam_policies.sync_demo_cameras_from_config()
        registered = cam_policies.get_cameras()

    playable = [c for c in registered if c.get("has_video_source")]
    missing = [c for c in registered if not c.get("has_video_source")]
    for c in missing:
        name = (c.get("name") or "Camera").strip()
        src = c.get("source", "")
        print(f"SKIP {name}: video not found at {src}")
    return playable


if __name__ == "__main__":
    mp.freeze_support()

    valid_cams = get_cameras_to_run()
    if not valid_cams:
        print(
            "No runnable cameras. Add cameras in Camera Setup (dashboard) with valid video paths,\n"
            "or set DEMO_CAMERAS in config.py for a first-time empty install."
        )
        raise SystemExit(1)

    print(f"Running {len(valid_cams)} camera(s) from Camera Setup (deleted cameras are not restored).\n")
    for cam in valid_cams:
        print(f"  - {cam.get('name')}: {cam.get('source')} -> {cam.get('location_name')}")
    print()
    with mp.Pool(processes=len(valid_cams)) as pool:
        results = pool.map(_process_camera_worker, valid_cams)

    processed = sum(1 for ok in results if ok)
    print(f"\nDone. Processed {processed}/{len(valid_cams)} camera video(s) in parallel.")
    print("Open http://127.0.0.1:5000/dashboard-v2 -> All Cameras -> Refresh.")
