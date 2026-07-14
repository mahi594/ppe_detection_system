"""
Run PPE detection for cameras registered in Camera Setup (camera_policies.json).

Run (with server.py already running in another terminal):
    python backend/scripts/run_demo_cameras.py              # all cameras in parallel (default)
    python backend/scripts/run_demo_cameras.py --sequential # one camera at a time
    python backend/scripts/run_demo_cameras.py --camera "camera 2"  # single camera only (test)

Uses whatever cameras you saved in Camera Setup — does NOT re-add cameras you deleted.
On a fresh install with no cameras, seeds once from config.settings DEMO_CAMERAS.
"""
import argparse
import multiprocessing as mp
import os
import signal
import sys
import time

# Project root + backend on sys.path (run as backend/scripts/run_demo_cameras.py)
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
import backend._bootstrap  # noqa: F401

from services import camera_policies as cam_policies

_active_children = []
_stop_count = 0
POLL_INTERVAL_SEC = 0.25
JOIN_TIMEOUT_SEC = 8
# Stagger parallel worker starts on Windows so all cameras (incl. camera 3) spawn.
PARALLEL_START_STAGGER_SEC = 3.0 if sys.platform == "win32" else 0.0


def _source_is_runnable(source):
    """True for video files, RTSP/HTTP streams, and webcam indices (including 0)."""
    if source is None:
        return False
    if isinstance(source, (int, float)):
        return int(source) >= 0
    src = str(source).strip()
    if not src or src.lower() == "virtual":
        return False
    if src.isdigit():
        return True
    lower = src.lower()
    if lower.startswith(("http://", "https://", "rtsp://")):
        return True
    return os.path.isfile(src)


def _configure_parallel_runtime():
    """Allow multiple PyTorch/OpenMP workers (required for 3 parallel cameras on Windows)."""
    os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
    os.environ.setdefault("OMP_NUM_THREADS", "1")


def _stop_all_children(force=False):
    """Terminate worker processes; return True when all are gone."""
    for proc in list(_active_children):
        if proc.is_alive():
            proc.terminate()
    deadline = time.time() + (2 if force else JOIN_TIMEOUT_SEC)
    for proc in list(_active_children):
        remaining = max(0.0, deadline - time.time())
        if remaining > 0:
            proc.join(timeout=remaining)
    still_alive = [p for p in _active_children if p.is_alive()]
    return not still_alive


def _sigint_handler(_signum, _frame):
    """Ctrl+C (or Ctrl+Break on Windows): stop workers; second press forces exit."""
    global _stop_count
    _stop_count += 1
    if _stop_count >= 2:
        print("\nForce quit.")
        _stop_all_children(force=True)
        os._exit(130)
    print("\nCtrl+C — stopping cameras (press Ctrl+C again to force quit)...")
    _stop_all_children(force=False)
    raise KeyboardInterrupt


def _is_webcam_source(source):
    if isinstance(source, (int, float)):
        return int(source) >= 0
    return isinstance(source, str) and str(source).strip().isdigit()


def _probe_mjpeg_url(url: str, timeout: int = 12) -> None:
    import urllib.error
    import urllib.request

    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if resp.status != 200:
            raise OSError(f"HTTP {resp.status}")
        got = 0
        while got < 4096:
            chunk = resp.read(1024)
            if not chunk:
                break
            got += len(chunk)
        if got < 512:
            raise OSError("stream returned no video data")


def _resolve_worker_source(cam):
    """Use server MJPEG for webcams so dashboard live view + detection can share one camera."""
    src = cam.get("source")
    cam_id = (cam.get("id") or "").strip()
    name = (cam.get("name") or "Camera").strip()
    if not cam_id or not _is_webcam_source(src):
        return src
    base = os.environ.get("PPE_SERVER_URL", "http://127.0.0.1:5000").rstrip("/")
    feed_urls = [
        f"{base}/api/camera-policies/cameras/{cam_id}/detection-feed",
        f"{base}/api/camera-policies/cameras/{cam_id}/live-stream",
    ]
    errors = []
    for url in feed_urls:
        try:
            _probe_mjpeg_url(url)
            print(f"[{name}] Using shared server webcam feed: {url}")
            return url
        except Exception as exc:
            errors.append(f"{url}: {exc}")
    print(f"[{name}] Server video feed unavailable:")
    for line in errors:
        print(f"  - {line}")
    if any("404" in line for line in errors):
        print(
            f"[{name}] Restart server.py from the project folder, then run detection again "
            "(the running server is missing the latest webcam-sharing endpoints)."
        )
    print(
        f"[{name}] Falling back to direct webcam open — close dashboard live view "
        "if frames are black or OpenCV cannot grab frames."
    )
    return src


def _process_camera_worker(cam):
    """Process one camera video in a separate process."""
    _configure_parallel_runtime()
    import detection.model_loader  # noqa: F401 — ultralytics compat in worker process
    from ultralytics import YOLO
    from detection.runner import main
    from paths import MODEL_PATH

    src = _resolve_worker_source(cam)
    loc = (cam.get("location_name") or "").strip()
    name = (cam.get("name") or "Camera").strip()
    if _is_webcam_source(src) and cam_id:
        print(
            f"[{name}] ERROR: Webcam is in use by the dashboard/server. "
            "Stop run_demo_cameras, restart server.py, open the dashboard live view once, "
            "then run detection again so it can use the shared server feed."
        )
        sys.exit(1)
    if not _source_is_runnable(src):
        print(f"[{name}] SKIP: no runnable video source configured ({src!r}).")
        sys.exit(1)

    cam_id = (cam.get("id") or "").strip()
    print(f"[{name}] Starting | Location: {loc} | Camera ID: {cam_id or 'n/a'}")
    model = YOLO(MODEL_PATH)
    ok = main(
        source=src,
        location_name=loc,
        camera_id=cam_id or None,
        camera_name=name,
        show_gui=False,
        model=model,
    )
    print(f"[{name}] Finished.")
    if ok is False:
        sys.exit(1)
    return True


def _camera_name_for_process(proc, processes, valid_cams):
    """Best-effort camera label for a worker process."""
    try:
        idx = processes.index(proc)
        if 0 <= idx < len(valid_cams):
            return (valid_cams[idx].get("name") or f"Camera {idx + 1}").strip()
    except ValueError:
        pass
    return "Camera"


def _print_camera_progress(valid_cams, processes, finished_names=None):
    """Show how many cameras finished vs still running."""
    total = len(valid_cams)
    finished = sum(1 for p in processes if not p.is_alive())
    remaining = total - finished
    print(
        f"\n--- Camera progress: {finished}/{total} finished, "
        f"{remaining} still processing ---"
    )
    if finished_names:
        for name in finished_names:
            print(f"  [OK] {name} finished")
    for proc in processes:
        if proc.is_alive():
            continue
        idx = processes.index(proc)
        name = _camera_name_for_process(proc, processes, valid_cams)
        code = proc.exitcode
        if code not in (0, None):
            print(f"  [FAILED] {name} exited with code {code}")
    alive = [p for p in processes if p.is_alive()]
    if alive:
        print("  Still running:")
        for proc in alive:
            print(f"  • {_camera_name_for_process(proc, processes, valid_cams)}")


def _wait_for_processes(processes, valid_cams=None):
    """Poll until all processes exit so the main thread can handle Ctrl+C."""
    total = len(processes)
    reported_done = set()
    while True:
        alive = [p for p in processes if p.is_alive()]
        if valid_cams:
            for proc in processes:
                key = id(proc)
                if proc.is_alive() or key in reported_done:
                    continue
                reported_done.add(key)
                name = _camera_name_for_process(proc, processes, valid_cams)
                _print_camera_progress(valid_cams, processes, [name])
        if not alive:
            if valid_cams and len(reported_done) < total:
                _print_camera_progress(valid_cams, processes)
            return
        for proc in alive:
            proc.join(timeout=POLL_INTERVAL_SEC)


def _run_one_camera(cam, index, total):
    name = (cam.get("name") or f"Camera {index}").strip()
    print(f"\n>>> Starting camera {index}/{total}: {name} ({total - index + 1} left including this one)")
    proc = mp.Process(target=_process_camera_worker, args=(cam,), daemon=False)
    proc.start()
    _active_children.append(proc)
    try:
        _wait_for_processes([proc], [cam])
    finally:
        if proc in _active_children:
            _active_children.remove(proc)
    done = index
    print(f">>> Progress: {done}/{total} finished, {total - done} remaining")
    return proc.exitcode == 0


def _run_parallel(valid_cams):
    total = len(valid_cams)
    print(f"\n>>> Processing {total} camera(s) in parallel (0/{total} finished, {total} in progress)")
    if sys.platform == "win32":
        print(
            "Windows: using KMP_DUPLICATE_LIB_OK and staggered worker starts "
            f"({PARALLEL_START_STAGGER_SEC:g}s) so all cameras launch.\n"
        )
    processes = []
    for i, cam in enumerate(valid_cams):
        name = (cam.get("name") or f"Camera {i + 1}").strip()
        proc = mp.Process(target=_process_camera_worker, args=(cam,), daemon=False)
        proc.start()
        processes.append(proc)
        print(f"  Worker started: {name} (pid {proc.pid})")
        if PARALLEL_START_STAGGER_SEC > 0 and i + 1 < total:
            time.sleep(PARALLEL_START_STAGGER_SEC)
    _active_children.extend(processes)
    try:
        _wait_for_processes(processes, valid_cams)
    finally:
        for proc in processes:
            if proc in _active_children:
                _active_children.remove(proc)
    success = 0
    for proc, cam in zip(processes, valid_cams):
        name = (cam.get("name") or "Camera").strip()
        if proc.exitcode == 0:
            success += 1
        elif proc.exitcode is not None:
            print(f"  [FAILED] {name} (exit code {proc.exitcode})")
    return success


def _use_parallel_workers(camera_count):
    try:
        from config.settings import PARALLEL_CAMERA_WORKERS
        return bool(PARALLEL_CAMERA_WORKERS) and camera_count > 1
    except ImportError:
        return sys.platform != "win32" and camera_count > 1


def get_cameras_to_run():
    """Cameras from Camera Setup that have a playable video file on disk."""
    registered = cam_policies.get_cameras()
    if not registered:
        print("No cameras in Camera Setup — seeding once from config.settings DEMO_CAMERAS...")
        cam_policies.sync_demo_cameras_from_config()
        registered = cam_policies.get_cameras()

    playable = [c for c in registered if c.get("has_video_source")]
    missing = [c for c in registered if not c.get("has_video_source")]
    for c in missing:
        name = (c.get("name") or "Camera").strip()
        src = c.get("source", "")
        print(f"SKIP {name}: video not found at {src}")
    return playable


def _filter_cameras(cameras, only):
    """Match camera name or id (case-insensitive), e.g. 'camera 2' or 'cam_c9edfff5'."""
    needle = (only or "").strip().lower()
    if not needle:
        return cameras
    matched = []
    for cam in cameras:
        name = (cam.get("name") or "").strip().lower()
        cam_id = (cam.get("id") or "").strip().lower()
        if needle == name or needle == cam_id or needle in name:
            matched.append(cam)
    return matched


if __name__ == "__main__":
    mp.freeze_support()
    _configure_parallel_runtime()

    parser = argparse.ArgumentParser(description="Run PPE detection on registered cameras.")
    parser.add_argument(
        "--camera",
        metavar="NAME_OR_ID",
        help='Run only this camera (e.g. "camera 2" or cam_c9edfff5).',
    )
    parser.add_argument(
        "--parallel",
        action="store_true",
        help="Force all cameras at once (default when PARALLEL_CAMERA_WORKERS=True).",
    )
    parser.add_argument(
        "--sequential",
        action="store_true",
        help="One camera at a time (less CPU, clearer logs).",
    )
    args = parser.parse_args()

    valid_cams = get_cameras_to_run()
    if args.camera:
        all_cams = list(valid_cams)
        valid_cams = _filter_cameras(valid_cams, args.camera)
        if not valid_cams:
            names = ", ".join((c.get("name") or "?") for c in all_cams) or "(none)"
            print(f'No camera matched "{args.camera}". Registered: {names}')
            raise SystemExit(1)
        print(f'Test mode: running only "{args.camera}" ({len(valid_cams)} camera).\n')

    if not valid_cams:
        print(
            "No runnable cameras. Add cameras in Camera Setup (dashboard) with valid video paths,\n"
            "or set DEMO_CAMERAS in config/settings.py for a first-time empty install."
        )
        raise SystemExit(1)

    if args.sequential and args.parallel:
        print("Use only one of --parallel or --sequential.")
        raise SystemExit(2)
    if args.camera and (args.parallel or args.sequential):
        print("Note: --camera runs a single worker; --parallel/--sequential apply to all cameras only.")
    parallel = False
    if args.sequential:
        parallel = False
    elif args.parallel:
        parallel = len(valid_cams) > 1
    else:
        parallel = _use_parallel_workers(len(valid_cams))
    mode = "parallel" if parallel else "sequential"
    if len(valid_cams) > 1 and parallel:
        print(f"Running {len(valid_cams)} camera(s) in PARALLEL (all at once).\n")
    else:
        print(f"Running {len(valid_cams)} camera(s) from Camera Setup ({mode}).\n")
    for cam in valid_cams:
        print(f"  - {cam.get('name')}: {cam.get('source')} -> {cam.get('location_name')}")
    print(
        "Press Ctrl+C once to stop (may take up to a few seconds while the current frame finishes).\n"
        "Press Ctrl+C twice to force quit immediately.\n"
    )

    signal.signal(signal.SIGINT, _sigint_handler)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _sigint_handler)

    processed = 0
    try:
        if parallel:
            processed = _run_parallel(valid_cams)
        else:
            total = len(valid_cams)
            for idx, cam in enumerate(valid_cams, start=1):
                if _run_one_camera(cam, idx, total):
                    processed += 1
    except KeyboardInterrupt:
        _stop_all_children(force=False)
        raise SystemExit(130)

    total = len(valid_cams)
    print(f"\n=== All cameras complete: {processed}/{total} processed successfully ({mode} mode) ===")
    print("run_demo_cameras.py is exiting. You can close this terminal or run again.")
    print("Open http://127.0.0.1:5000/dashboard -> All Cameras -> Refresh.")
