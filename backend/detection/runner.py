"""Main detection loop: open video source, run YOLO, save violations."""
import detection.model_loader  # noqa: F401 — ultralytics compat before YOLO load
import os
import queue
import signal
import threading
import time
from collections import deque

import cv2
from ultralytics import YOLO

from config.settings import (
    VIDEO_SOURCE,
    CONFIDENCE_THRESHOLD,
    PERSON_MIN_CONFIDENCE,
    NO_HELMET_MIN_CONFIDENCE,
    NO_VEST_MIN_CONFIDENCE,
    NO_MASK_MIN_CONFIDENCE,
    NO_GLASSES_MIN_CONFIDENCE,
    HELMET_CONFIRM_WINDOW_FRAMES,
    HELMET_CONFIRM_REQUIRED_FRAMES,
    VEST_CONFIRM_WINDOW_FRAMES,
    VEST_CONFIRM_REQUIRED_FRAMES,
    MASK_CONFIRM_WINDOW_FRAMES,
    MASK_CONFIRM_REQUIRED_FRAMES,
    GLASSES_CONFIRM_WINDOW_FRAMES,
    GLASSES_CONFIRM_REQUIRED_FRAMES,
    ENABLE_EMAIL_ALERTS,
    EMAIL_COOLDOWN_SEC,
    SAME_PERSON_THRESHOLD,
    PERSON_LEFT_FRAME_SEC,
    PERSON_LEFT_FRAME_SEC_FILE,
    ONE_PPE_SNAPSHOT_PER_VIDEO_FILE,
    NEW_PERSON_MIN_DISTANCE_FRAC,
    PERSON_SCENE_COOLDOWN_SEC,
    PER_PERSON_VIOLATION_TRACKING,
    ENABLE_SCENE_BREAK_RESET,
    SCENE_BREAK_NO_PERSON_SEC,
    ENABLE_SCENE_BREAK_VISUAL_RESET,
    SCENE_BREAK_VISUAL_CORRELATION,
    SCENE_MIN_SECONDS_BETWEEN_SAVES,
    SEGMENT_MAX_VEHICLE_VIOLATIONS,
    CLEAR_REPORTED_PERSONS_ON_SCENE_BREAK,
    SAME_VEHICLE_THRESHOLD,
    VEHICLE_LEFT_FRAME_SEC,
    VEHICLE_RE_ALERT_SEC,
    VIOLATION_SAVE_COOLDOWN_SEC,
    LOCATION_NAME,
    CLIP_FPS,
    CLIP_PRE_SEC,
    CLIP_POST_SEC,
    SAVE_OUTPUT_FRAMES,
)
from paths import MODEL_PATH
from detection.constants import (
    PERSON_DETECTED_VIOLATION_LABEL,
    VEHICLE_DETECTED_VIOLATION_LABEL,
)
from detection.display import check_opencv_gui, _get_screen_size, _resize_for_display, save_frame
from detection.detections import (
    extract_detections,
    frame_has_person,
    get_person_detections,
    get_primary_person_detection,
    get_primary_vehicle_detection,
    frame_has_vehicle_in_areas,
    get_vehicle_detections,
)
from detection.polygons import (
    adjust_box_to_full_frame,
    box_center_in_polygons,
    detection_frame_metrics,
    get_polygons_from_camera_areas,
)
from detection.zone_crop import (
    apply_zone_crop,
    format_bounds_percent,
    get_zone_crop_bounds,
)
from detection.ppe_rules import (
    get_violation_types_for_person,
    get_zone_ppe_violations,
    person_has_ppe_violation,
)
from detection.zones import (
    format_violation_area_names,
    get_enabled_rules_from_areas,
    get_monitored_zone_persons,
    get_persons_for_rule,
    get_polygon_for_box,
)
from detection.tracking import (
    refresh_reported_persons,
    prune_stale_reported_persons,
    clear_reported_persons_if_zone_empty,
    get_unreported_persons,
    get_genuinely_unreported_persons,
    expand_persons_near_anchors,
    register_reported_persons,
    person_matches_saved_violation,
    refresh_reported_and_check_same,
    _person_matches_tracked,
)
from detection.scene import (
    _frame_scene_signature,
    _scene_histogram_similarity,
    _clear_confirmation_histories,
)
from detection.snapshots import save_violation_image
from detection.clips import _write_clip_thread
from detection.video_source import open_ip_camera, open_local_capture, frame_is_usable, warmup_capture


PPE_RULE_IDS = frozenset({"ppe", "no_helmet", "no_vest", "no_glasses", "no_mask", "no_gloves"})


def _selected_ppe_rules(enabled_rules):
    if not enabled_rules:
        return {"ppe"}
    if "ppe" in enabled_rules:
        return {"no_helmet", "no_vest", "no_glasses", "no_mask", "no_gloves"}
    return {rid.strip().lower() for rid in enabled_rules if rid and str(rid).strip().lower() in PPE_RULE_IDS}


def _persons_for_zone_check(persons, crop_meta):
    if not crop_meta:
        return list(persons or [])
    adjusted = []
    for person in persons or []:
        entry = dict(person)
        entry["box"] = adjust_box_to_full_frame(person.get("box"), crop_meta)
        adjusted.append(entry)
    return adjusted


def main(source=None, location_name=None, camera_id=None, camera_name=None, show_gui=None, model=None):
    active_source = source if source is not None else VIDEO_SOURCE
    active_location = location_name if location_name is not None else LOCATION_NAME
    active_camera_id = (camera_id or "").strip()
    active_camera_name = (camera_name or "").strip()
    if not active_camera_name and active_camera_id:
        try:
            from services import camera_policies as cam_policies
            cam = cam_policies.get_camera(active_camera_id)
            if cam:
                active_camera_name = (cam.get("name") or "").strip()
        except Exception:
            pass
    if not active_camera_id and not active_camera_name:
        try:
            from services import camera_policies as cam_policies
            src_abs = os.path.normcase(os.path.abspath(str(active_source)))
            if os.path.isfile(src_abs):
                for cam in cam_policies.get_cameras():
                    cam_src = cam.get("source")
                    if not cam_src:
                        continue
                    try:
                        if os.path.normcase(os.path.abspath(str(cam_src))) == src_abs:
                            active_camera_id = (cam.get("id") or "").strip()
                            active_camera_name = (cam.get("name") or "").strip()
                            loc = (cam.get("location_name") or "").strip()
                            if loc:
                                active_location = loc
                            break
                    except (OSError, TypeError):
                        continue
        except Exception:
            pass
    if active_camera_id or active_camera_name:
        print(f"Camera: {active_camera_name or active_camera_id} (id={active_camera_id or 'n/a'})")
    if show_gui is None:
        show_gui = source is None

    if model is None:
        print("Loading PPE Detection model...")
        model = YOLO(MODEL_PATH)
        print("Model loaded successfully!")
    else:
        print("Using loaded PPE Detection model.")
    try:
        from services import email_alert
        if ENABLE_EMAIL_ALERTS and email_alert.is_email_configured():
            print(
                "Email alerts enabled for "
                f"{email_alert.email_alert_camera_filter_label()} "
                "(location, camera, area/zone, date & time)."
            )
            smtp_ok, smtp_msg = email_alert.verify_smtp_connection()
            if smtp_ok:
                print(smtp_msg)
            else:
                print(f"WARNING: {smtp_msg}")
                print("Violation emails will fail until SMTP is fixed. Use run_demo_cameras.py (not app.py alone).")
        elif not ENABLE_EMAIL_ALERTS:
            print("Email alerts disabled (set ENABLE_EMAIL_ALERTS = True in config.py to enable).")
        else:
            print("Email alerts disabled. Set SENDER_EMAIL and EMAIL_PASSWORD in .env to enable.")
    except Exception:
        pass

    # Check if OpenCV GUI is available
    gui_available = show_gui and check_opencv_gui()
    if not gui_available:
        print("Warning: OpenCV GUI (cv2.imshow) is not available.")
        if SAVE_OUTPUT_FRAMES:
            print("Frames will be saved to 'output_frames' directory instead.")
        else:
            print("Debug frame dumps are off (SAVE_OUTPUT_FRAMES=False) — disk will not fill with output_frames.")
        print("To enable GUI, install: pip install opencv-contrib-python")
        print("Press Ctrl+C to stop processing.\n")
    else:
        print("GUI available. Press Q or Esc in the video window to quit.\n")
        cv2.namedWindow("PPE Detection System", cv2.WINDOW_NORMAL)

    # Initialize video capture
    print(f"\n{'='*60}")
    print(f"Connecting to video source: {active_source}")
    print(f"Location: {active_location}")
    print(f"{'='*60}\n")
    
    # For IP camera streams, try multiple methods (OpenCV then HTTP MJPEG reader)
    if isinstance(active_source, str) and ("http://" in active_source or "https://" in active_source or "rtsp://" in active_source):
        capture = open_ip_camera(active_source)
        if capture is None:
            print(f"\n{'='*60}")
            print("ERROR: Could not open IP camera stream")
            print(f"{'='*60}")
            print("\nTroubleshooting: Verify the URL works in a browser and check firewall/network.")
            if "detection-feed" in active_source:
                print("For webcam detection, ensure server.py is running on port 5000.")
            return False
    else:
        # Local camera (integer index) or recorded video file (string path)
        if isinstance(active_source, str) and not str(active_source).strip().isdigit():
            print(f"Opening video file: {active_source}")
        else:
            print(f"Opening local camera: {active_source}")
        capture = open_local_capture(active_source)
        if capture is None or not capture.isOpened():
            print(f"Error: Could not open video source: {active_source}")
            if isinstance(active_source, str) and not active_source.isdigit():
                print("For a video file, ensure the path is correct and the file exists (e.g. recorded_footage.mp4).")
            else:
                print("For a webcam, close other apps using the camera and keep server.py running.")
            return False

    warmup_limit = (
        120
        if isinstance(active_source, str)
        and str(active_source).lower().startswith(("http://", "https://"))
        else 45
    )
    if not warmup_capture(capture, max_frames=warmup_limit):
        print("\nWARNING: Camera is returning black/empty frames.")
        print("If using a webcam: keep server.py running and leave dashboard live view open,")
        print("or close all live views and let detection open the webcam exclusively.")
        return False

    probe_ret, probe_frame = capture.read()
    if not probe_ret or not frame_is_usable(probe_frame):
        print("\nWARNING: Could not read a usable frame from the video source.")
        return False

    print("Video source opened successfully!")

    is_recorded_file = (
        isinstance(active_source, str)
        and not str(active_source).isdigit()
        and os.path.isfile(os.path.abspath(str(active_source)))
    )
    person_left_sec = PERSON_LEFT_FRAME_SEC_FILE if is_recorded_file else PERSON_LEFT_FRAME_SEC
    file_ppe_snapshot_saved = False
    file_vehicle_snapshot_saved = False
    if is_recorded_file:
        print(
            "Recorded file: plays once (no automatic loop). "
            "Timestamps on snapshots are real clock time while the file is processed."
        )
        if PER_PERSON_VIOLATION_TRACKING:
            print(
                "Per-person tracking: one snapshot per person until they leave the monitored zone "
                f"for {person_left_sec:g}s; same person can be reported again after they return.\n"
            )
            if ENABLE_SCENE_BREAK_RESET:
                print(
                    f"Vehicle dedup: max {SEGMENT_MAX_VEHICLE_VIOLATIONS} alert(s) per scene; "
                    f"no repeat within {VEHICLE_RE_ALERT_SEC}s; "
                    f"treat vehicle as gone after {VEHICLE_LEFT_FRAME_SEC}s out of zone.\n"
                )
        elif ONE_PPE_SNAPSHOT_PER_VIDEO_FILE:
            print("Recorded file: at most one PPE violation snapshot per camera run.\n")

    from services import camera_policies as cam_policies

    def _load_camera_areas():
        if active_camera_id:
            return cam_policies.get_detection_areas(active_camera_id)
        return cam_policies.get_areas_for_location(active_location)

    camera_areas = _load_camera_areas()
    area_rules_reload_every = 15  # pick up Camera Setup ROI/zoom changes without restarting detection

    def _camera_enabled_rules(areas):
        return get_enabled_rules_from_areas(areas)

    enabled_rules = _camera_enabled_rules(camera_areas)
    has_vehicle_zones = "vehicle_detected" in enabled_rules
    rule_labels = {
        "ppe": "PPE (helmet, vest, mask, glasses)",
        "person_detected": "Person in restricted area",
        "vehicle_detected": "Vehicle detected",
    }

    def _print_camera_areas(areas, label="loaded"):
        area_label = active_camera_id or active_location
        active = ", ".join(rule_labels.get(r, r) for r in sorted(enabled_rules))
        print(f"Violation rules {label} for camera '{area_label}': {active}")
        for area in areas or []:
            b = area.get("bounds") or [0, 0, 1, 1]
            bx = [max(0.0, min(1.0, float(v))) for v in b[:4]]
            pct = (
                f"x1={bx[0]*100:.0f}% y1={bx[1]*100:.0f}% "
                f"x2={bx[2]*100:.0f}% y2={bx[3]*100:.0f}%"
            )
            poly_count = len(area.get("detection_areas") or [])
            print(
                f"  - {area.get('name', 'Area')} ({area.get('id', '')}): "
                f"{poly_count} detection zone(s) | bounds {pct}"
            )

    zone_crop_bounds = get_zone_crop_bounds(camera_areas)

    if camera_areas:
        _print_camera_areas(camera_areas)
    else:
        print(f"No area rules for '{active_location}' — using PPE detection on full frame.")

    if zone_crop_bounds:
        print(
            f"Detection zoom ON — only the selected zone is analyzed "
            f"({format_bounds_percent(zone_crop_bounds)}). "
            "Set zone bounds to 0–100% on all sides to restore the full camera view."
        )
    elif camera_areas:
        print("Detection zoom OFF — full camera frame is analyzed.")

    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = capture.get(cv2.CAP_PROP_FPS)
    if width and height:
        print(f"Video properties: {width}x{height} @ {fps} FPS\n")
    else:
        print("Video properties: will show from first frame\n")

    frame_count = 0
    fps_start_time = time.time()
    fps_frame_count = 0
    run_control = {"stop": False}

    def _on_sigint(_signum, _frame):
        run_control["stop"] = True

    signal.signal(signal.SIGINT, _on_sigint)
    wait_ms = 30
    last_violation_save_time = 0
    last_person_scene_save_time = 0
    last_vehicle_save_time = 0
    last_email_time = 0
    violation_save_cooldown_sec = max(1, int(VIOLATION_SAVE_COOLDOWN_SEC))
    reported_persons = []  # [{"last_seen": ts, "box": (x1, y1, x2, y2), "confidence": conf}, ...]
    ppe_violation_locked = False  # True after first PPE save until everyone leaves the frame
    reported_vehicles = []  # [{"last_seen": ts, "box": (x1, y1, x2, y2), "confidence": conf}, ...]
    vehicle_presence_state = {
        "active": False,      # vehicle currently considered present in zone
        "reported": False,    # snapshot already saved for current continuous presence
        "last_seen": 0.0,
    }

    # Clip recording: rolling buffer (1 min before) + post queue (1 min after)
    clip_buffer = []
    clip_buffer_max = CLIP_PRE_SEC * CLIP_FPS
    last_clip_frame_time = 0
    clip_post_state = {"queue": None, "end_time": 0}  # shared with main loop and violation block
    helmet_history = deque(maxlen=max(1, int(HELMET_CONFIRM_WINDOW_FRAMES)))
    vest_history = deque(maxlen=max(1, int(VEST_CONFIRM_WINDOW_FRAMES)))
    mask_history = deque(maxlen=max(1, int(MASK_CONFIRM_WINDOW_FRAMES)))
    glasses_history = deque(maxlen=max(1, int(GLASSES_CONFIRM_WINDOW_FRAMES)))
    person_detected_history = deque(maxlen=max(1, int(HELMET_CONFIRM_WINDOW_FRAMES)))
    vehicle_detected_history = deque(maxlen=max(1, int(HELMET_CONFIRM_WINDOW_FRAMES)))
    prev_scene_signature = None
    scene_quiet_since = None  # no person AND no vehicle in zone (true clip gap)
    scene_segment_index = 1
    segment_vehicle_saves = 0
    segment_last_save_time = 0.0
    monitored_zone_empty_since = None
    monitored_zone_empty_frames = 0

    try:
        while not run_control["stop"]:
            ret, frame = capture.read()
            if not ret:
                print("End of video stream or failed to read frame.")
                break
            if run_control["stop"]:
                break
            loop_now = time.time()

            if frame_count > 0 and frame_count % area_rules_reload_every == 0:
                new_areas = _load_camera_areas()
                if new_areas != camera_areas:
                    camera_areas = new_areas
                    zone_crop_bounds = get_zone_crop_bounds(camera_areas)
                    _print_camera_areas(camera_areas, label="reloaded")
                    if zone_crop_bounds:
                        print(
                            f"Detection zoom updated ({format_bounds_percent(zone_crop_bounds)})."
                        )
                    else:
                        print("Detection zoom OFF — full camera frame.")
                enabled_rules = _camera_enabled_rules(camera_areas)
                has_vehicle_zones = "vehicle_detected" in enabled_rules

            detect_frame, crop_meta = apply_zone_crop(frame, zone_crop_bounds)
            is_zoomed = crop_meta is not None
            full_w, full_h = detection_frame_metrics(crop_meta, detect_frame)
            zone_polygons = get_polygons_from_camera_areas(camera_areas)

            # Run inference on cropped (zoomed) or full frame
            results = model(detect_frame, conf=CONFIDENCE_THRESHOLD)
            if run_control["stop"]:
                break
            has_boxes = len(results[0].boxes) > 0
            has_person = frame_has_person(results) if has_boxes else False
            dh, dw = detect_frame.shape[:2]
            zone_w, zone_h = full_w, full_h
            if is_zoomed and has_vehicle_zones:
                vehicle_in_zone_now = False
                if has_boxes:
                    for vehicle in get_vehicle_detections(results):
                        vbox = adjust_box_to_full_frame(vehicle["box"], crop_meta)
                        if box_center_in_polygons(vbox, zone_polygons, zone_w, zone_h):
                            vehicle_in_zone_now = True
                            break
            else:
                vehicle_in_zone_now = (
                    frame_has_vehicle_in_areas(results, camera_areas, zone_w, zone_h)
                    if has_boxes and has_vehicle_zones
                    else False
                )

            # Reset per-person memory only when nobody is visible in the frame (true "left").
            if has_person:
                monitored_zone_empty_since = None
                monitored_zone_empty_frames = 0
            else:
                monitored_zone_empty_frames += 1
                if monitored_zone_empty_since is None:
                    monitored_zone_empty_since = loop_now
                prev_count = len(reported_persons)
                if is_recorded_file:
                    empty_thresh = max(1, int((fps or 25.0) * person_left_sec))
                    if reported_persons and monitored_zone_empty_frames >= empty_thresh:
                        reported_persons = []
                        ppe_violation_locked = False
                        monitored_zone_empty_frames = 0
                        monitored_zone_empty_since = None
                        print(
                            f"No person in frame for {person_left_sec:g}s of video "
                            f"({empty_thresh} frames) — PPE lock cleared; "
                            "a new violation is allowed if someone returns."
                        )
                else:
                    cleared = clear_reported_persons_if_zone_empty(
                        reported_persons,
                        monitored_zone_empty_since,
                        person_left_sec,
                        loop_now,
                    )
                    if len(cleared) < len(reported_persons):
                        ppe_violation_locked = False
                    reported_persons = cleared
                if (
                    not is_recorded_file
                    and prev_count
                    and not reported_persons
                ):
                    print(
                        f"No person in frame for {person_left_sec:g}s — "
                        "person can be reported again when someone returns."
                    )

            if is_recorded_file and ENABLE_SCENE_BREAK_RESET:
                scene_break = False
                scene_reason = ""
                # Only treat as a new clip when BOTH person and vehicle/machinery are gone.
                # A brief "no person" frame while the loader is still visible was resetting
                # vehicle dedup and causing repeat "Vehicle detected" alerts.
                scene_is_quiet = not has_person and not vehicle_in_zone_now
                if scene_is_quiet:
                    if scene_quiet_since is None:
                        scene_quiet_since = loop_now
                    elif (loop_now - scene_quiet_since) >= SCENE_BREAK_NO_PERSON_SEC:
                        scene_break = True
                        scene_reason = "gap"
                else:
                    scene_quiet_since = None

                curr_sig = _frame_scene_signature(frame)
                if ENABLE_SCENE_BREAK_VISUAL_RESET:
                    if (
                        prev_scene_signature is not None
                        and (reported_persons or segment_vehicle_saves > 0)
                        and _scene_histogram_similarity(prev_scene_signature, curr_sig)
                        < SCENE_BREAK_VISUAL_CORRELATION
                    ):
                        scene_break = True
                        scene_reason = "cut"
                prev_scene_signature = curr_sig

                if scene_break:
                    if CLEAR_REPORTED_PERSONS_ON_SCENE_BREAK:
                        reported_persons = []
                        ppe_violation_locked = False
                        monitored_zone_empty_frames = 0
                        monitored_zone_empty_since = None
                    reported_vehicles = []
                    vehicle_presence_state["active"] = False
                    vehicle_presence_state["reported"] = False
                    vehicle_presence_state["last_seen"] = 0.0
                    last_person_scene_save_time = 0
                    last_violation_save_time = 0
                    segment_vehicle_saves = 0
                    segment_last_save_time = 0.0
                    scene_quiet_since = None
                    _clear_confirmation_histories(
                        helmet_history,
                        vest_history,
                        mask_history,
                        glasses_history,
                        person_detected_history,
                        vehicle_detected_history,
                    )
                    scene_segment_index += 1
                    print(
                        f"Scene break ({scene_reason}) — new segment #{scene_segment_index}; "
                        "person/vehicle tracking cleared — violations allowed for new scene."
                    )

            if not has_boxes:
                frame_count += 1
                continue

            h, w = dh, dw
            vehicle_in_zone = vehicle_in_zone_now if has_vehicle_zones else False
            if vehicle_in_zone:
                vehicle_presence_state["last_seen"] = loop_now
                if not vehicle_presence_state["active"]:
                    vehicle_presence_state["active"] = True
                    # Only arm a new vehicle alert if segment allows and cooldown expired.
                    if (
                        segment_vehicle_saves < SEGMENT_MAX_VEHICLE_VIOLATIONS
                        and (
                            not last_vehicle_save_time
                            or (loop_now - last_vehicle_save_time) >= VEHICLE_RE_ALERT_SEC
                        )
                    ):
                        vehicle_presence_state["reported"] = False
            else:
                if vehicle_presence_state["active"] and (
                    loop_now - vehicle_presence_state["last_seen"] >= VEHICLE_LEFT_FRAME_SEC
                ):
                    vehicle_presence_state["active"] = False
                    if (
                        segment_vehicle_saves < SEGMENT_MAX_VEHICLE_VIOLATIONS
                        and (
                            not last_vehicle_save_time
                            or (loop_now - last_vehicle_save_time) >= VEHICLE_RE_ALERT_SEC
                        )
                    ):
                        vehicle_presence_state["reported"] = False
            if not has_person and not vehicle_in_zone:
                frame_count += 1
                continue

            has_detection = has_boxes
            frame_detections = extract_detections(results) if has_detection else []
            all_persons = get_person_detections(results) if has_detection else []
            zone_persons_all = _persons_for_zone_check(all_persons, crop_meta)
            roi_persons = (
                get_monitored_zone_persons(zone_persons_all, camera_areas, zone_w, zone_h)
                if camera_areas
                else zone_persons_all
            )
            primary_person = get_primary_person_detection(results) if has_person else None

            if has_person and camera_areas and not roi_persons:
                if not vehicle_in_zone:
                    continue  # Person is outside the selected detection frame area

            person_detected = False
            vehicle_detected = False
            vehicle_only = (
                "vehicle_detected" in enabled_rules
                and "ppe" not in enabled_rules
                and "person_detected" not in enabled_rules
            )

            if "vehicle_detected" in enabled_rules and vehicle_in_zone:
                vehicle_detected_history.append(True)
                vd_hits = sum(1 for x in vehicle_detected_history if x)
                vehicle_detected = vd_hits >= HELMET_CONFIRM_REQUIRED_FRAMES
            else:
                vehicle_detected_history.append(False)

            if not has_person or not roi_persons:
                no_helmet = no_vest = no_glasses = no_mask = False
                person_detected_history.append(False)
            elif vehicle_only:
                no_helmet = no_vest = no_glasses = no_mask = False
                person_detected_history.append(False)
            else:
                if "person_detected" in enabled_rules:
                    pd_persons = get_persons_for_rule(
                        roi_persons, camera_areas, zone_w, zone_h, "person_detected"
                    )
                    person_detected_history.append(bool(pd_persons))
                    pd_hits = sum(1 for x in person_detected_history if x)
                    person_detected = pd_hits >= HELMET_CONFIRM_REQUIRED_FRAMES
                else:
                    person_detected_history.append(False)

                selected_ppe_rules = _selected_ppe_rules(enabled_rules)
                if selected_ppe_rules:
                    ppe_persons = get_persons_for_rule(
                        roi_persons, camera_areas, zone_w, zone_h, "ppe"
                    )
                    zone_persons = list(ppe_persons)
                    no_helmet, no_vest, no_glasses, no_mask, _, _ = (
                        get_zone_ppe_violations(zone_persons, frame_detections, detect_frame, rule_ids=selected_ppe_rules)
                    )
                    helmet_history.append(no_helmet and ("no_helmet" in selected_ppe_rules or "ppe" in enabled_rules))
                    vest_history.append(no_vest and ("no_vest" in selected_ppe_rules or "ppe" in enabled_rules))
                    mask_history.append(no_mask and ("no_mask" in selected_ppe_rules or "ppe" in enabled_rules))
                    glasses_history.append(no_glasses and ("no_glasses" in selected_ppe_rules or "no_gloves" in selected_ppe_rules or "ppe" in enabled_rules))
                    no_helmet = sum(1 for x in helmet_history if x) >= HELMET_CONFIRM_REQUIRED_FRAMES if ("no_helmet" in selected_ppe_rules or "ppe" in enabled_rules) else False
                    no_vest = sum(1 for x in vest_history if x) >= VEST_CONFIRM_REQUIRED_FRAMES if ("no_vest" in selected_ppe_rules or "ppe" in enabled_rules) else False
                    no_mask = sum(1 for x in mask_history if x) >= MASK_CONFIRM_REQUIRED_FRAMES if ("no_mask" in selected_ppe_rules or "ppe" in enabled_rules) else False
                    no_glasses = sum(1 for x in glasses_history if x) >= GLASSES_CONFIRM_REQUIRED_FRAMES if ("no_glasses" in selected_ppe_rules or "no_gloves" in selected_ppe_rules or "ppe" in enabled_rules) else False
                else:
                    no_helmet = no_vest = no_glasses = no_mask = False

            has_violation = (
                vehicle_detected
                or person_detected
                or any([no_helmet, no_vest, no_glasses, no_mask])
            )

            annotated_frame = results[0].plot()
            raw_snapshot_frame = detect_frame.copy()
            snapshot_frame = annotated_frame.copy()
            now = time.time()
            # Feed clip buffer at CLIP_FPS (pre-violation)
            if now - last_clip_frame_time >= 1.0 / CLIP_FPS:
                clip_buffer.append(annotated_frame.copy())
                if len(clip_buffer) > clip_buffer_max:
                    clip_buffer.pop(0)
                last_clip_frame_time = now
            # Feed post-violation queue at CLIP_FPS if we're recording a clip
            if clip_post_state["queue"] is not None:
                if now < clip_post_state["end_time"]:
                    if now - clip_post_state.get("last_put", 0) >= 1.0 / CLIP_FPS:
                        try:
                            clip_post_state["queue"].put(annotated_frame.copy(), block=False)
                            clip_post_state["last_put"] = now
                        except queue.Full:
                            pass
                else:
                    try:
                        clip_post_state["queue"].put(None, block=False)
                    except queue.Full:
                        pass
                    clip_post_state["queue"] = None

            same_vehicle_still_in_frame = False
            person_violation = person_detected or any([no_helmet, no_vest, no_glasses, no_mask])
            if has_detection and all_persons:
                reported_persons = refresh_reported_persons(
                    all_persons,
                    reported_persons,
                    w, h,
                    SAME_PERSON_THRESHOLD,
                    person_left_sec,
                )
                if not is_recorded_file:
                    pruned = prune_stale_reported_persons(
                        reported_persons, person_left_sec, loop_now
                    )
                    # Only unlock when every tracked person has left — not when one of a group expires.
                    if not pruned and reported_persons:
                        ppe_violation_locked = False
                    reported_persons = pruned
                if vehicle_in_zone:
                    primary_vehicle = get_primary_vehicle_detection(results)
                    if primary_vehicle:
                        reported_vehicles, same_vehicle_still_in_frame = refresh_reported_and_check_same(
                            primary_vehicle,
                            reported_vehicles,
                            w, h,
                            SAME_VEHICLE_THRESHOLD,
                            VEHICLE_LEFT_FRAME_SEC,
                        )

            # Save violation only when: detection, cooldown passed, and not already reported while still in frame
            if has_detection and has_violation and (time.time() - last_violation_save_time) >= violation_save_cooldown_sec:
                skip_person_save = False
                persons_to_register = []
                relevant_persons = []
                if (
                    is_recorded_file
                    and ONE_PPE_SNAPSHOT_PER_VIDEO_FILE
                    and file_ppe_snapshot_saved
                    and person_violation
                ):
                    skip_person_save = True
                # After first PPE alert for people still in frame, do not spam more PPE snapshots.
                if person_violation and ppe_violation_locked:
                    skip_person_save = True
                if person_violation and not skip_person_save:
                    if is_zoomed and not camera_areas:
                        relevant_persons = list(all_persons)
                    elif camera_areas:
                        relevant_persons = list(roi_persons)
                    else:
                        relevant_persons = list(all_persons)
                    if not relevant_persons:
                        skip_person_save = True
                    elif PER_PERSON_VIOLATION_TRACKING:
                        unreported = get_unreported_persons(
                            relevant_persons,
                            reported_persons,
                            w, h,
                            SAME_PERSON_THRESHOLD,
                            person_left_sec,
                            NEW_PERSON_MIN_DISTANCE_FRAC,
                        )
                        if person_detected:
                            unreported_violators = [
                                p for p in unreported
                                if not person_matches_saved_violation(
                                    p,
                                    reported_persons,
                                    w,
                                    h,
                                )
                            ]
                        else:
                            unreported_violators = [
                                p for p in unreported
                                if person_has_ppe_violation(
                                    p, frame_detections, detect_frame, rule_ids=selected_ppe_rules
                                )
                                and not person_matches_saved_violation(
                                    p,
                                    reported_persons,
                                    w,
                                    h,
                                )
                            ]
                        if unreported_violators:
                            persons_to_register = expand_persons_near_anchors(
                                unreported_violators,
                                relevant_persons or all_persons,
                                w, h,
                                SAME_PERSON_THRESHOLD,
                            )
                            if persons_to_register:
                                skip_person_save = False
                                save_nh = save_nv = save_ng = save_nm = False
                                for p in unreported_violators:
                                    nh, nv, ng, nm, _ = get_violation_types_for_person(
                                        p, frame_detections, detect_frame, rule_ids=selected_ppe_rules
                                    )
                                    save_nh = save_nh or nh
                                    save_nv = save_nv or nv
                                    save_ng = save_ng or ng
                                    save_nm = save_nm or nm
                                no_helmet, no_vest, no_glasses, no_mask = (
                                    save_nh, save_nv, save_ng, save_nm
                                )
                        else:
                            skip_person_save = True
                        if (
                            not skip_person_save
                            and not unreported_violators
                            and last_person_scene_save_time
                            and (time.time() - last_person_scene_save_time) < PERSON_SCENE_COOLDOWN_SEC
                        ):
                            skip_person_save = True
                    else:
                        genuinely_new = get_genuinely_unreported_persons(
                            relevant_persons,
                            reported_persons,
                            w, h,
                            SAME_PERSON_THRESHOLD,
                            person_left_sec,
                            NEW_PERSON_MIN_DISTANCE_FRAC,
                        )
                        any_tracked_in_zone = any(
                            _person_matches_tracked(
                                p, reported_persons, w, h,
                                SAME_PERSON_THRESHOLD, person_left_sec,
                            )
                            for p in relevant_persons
                        )
                        if genuinely_new:
                            skip_person_save = False
                            persons_to_register = list(relevant_persons)
                        elif any_tracked_in_zone:
                            skip_person_save = True
                        elif not reported_persons:
                            skip_person_save = False
                            persons_to_register = list(relevant_persons)
                        else:
                            skip_person_save = True
                        if (
                            not skip_person_save
                            and last_person_scene_save_time
                            and (time.time() - last_person_scene_save_time) < PERSON_SCENE_COOLDOWN_SEC
                            and (any_tracked_in_zone or reported_persons)
                        ):
                            skip_person_save = True
                elif person_violation:
                    skip_person_save = True

                vehicle_already_reported = vehicle_detected and vehicle_presence_state["reported"]
                vehicle_on_cooldown = (
                    vehicle_detected
                    and last_vehicle_save_time
                    and (loop_now - last_vehicle_save_time) < VEHICLE_RE_ALERT_SEC
                )
                vehicle_skip = vehicle_detected and (
                    vehicle_already_reported
                    or same_vehicle_still_in_frame
                    or vehicle_on_cooldown
                )
                if (
                    vehicle_detected
                    and SEGMENT_MAX_VEHICLE_VIOLATIONS > 0
                    and segment_vehicle_saves >= SEGMENT_MAX_VEHICLE_VIOLATIONS
                ):
                    vehicle_skip = True
                if (
                    is_recorded_file
                    and ONE_PPE_SNAPSHOT_PER_VIDEO_FILE
                    and file_vehicle_snapshot_saved
                    and vehicle_detected
                ):
                    vehicle_skip = True
                if vehicle_detected and not person_violation:
                    skip_save = vehicle_skip
                elif person_violation and not vehicle_detected:
                    skip_save = skip_person_save
                elif vehicle_detected and person_violation:
                    skip_save = vehicle_skip and skip_person_save
                else:
                    skip_save = False

                has_new_person_violator = bool(
                    PER_PERSON_VIOLATION_TRACKING and persons_to_register
                )
                if (
                    not skip_save
                    and segment_last_save_time
                    and (loop_now - segment_last_save_time) < SCENE_MIN_SECONDS_BETWEEN_SAVES
                    and not has_new_person_violator
                ):
                    skip_save = True

                if skip_save:
                    pass  # Same person/vehicle still in frame – don't report again until they leave
                else:
                    save_zone_name = format_violation_area_names(
                        camera_areas,
                        zone_w,
                        zone_h,
                        results,
                        primary_person,
                        vehicle_detected,
                        person_detected,
                        person_violation,
                    )
                    save_area_rule = ""
                    if camera_areas:
                        primary_box = None
                        if vehicle_detected:
                            pv = get_primary_vehicle_detection(results)
                            primary_box = pv.get("box") if pv else None
                        elif primary_person:
                            primary_box = primary_person.get("box")
                        poly, parent = get_polygon_for_box(
                            primary_box,
                            camera_areas,
                            zone_w,
                            zone_h,
                        )
                        if poly:
                            save_zone_name = (poly.get("name") or save_zone_name or "").strip() or save_zone_name
                        elif parent and len(camera_areas) == 1:
                            zone_label = (parent.get("name") or "").strip()
                            if zone_label:
                                save_zone_name = zone_label
                        if vehicle_detected:
                            save_area_rule = "vehicle_detected"
                        elif person_detected:
                            save_area_rule = "person_detected"
                        else:
                            save_area_rule = "ppe"
                    path, dt_str, basename, clip_basename = save_violation_image(
                        snapshot_frame,
                        raw_frame=raw_snapshot_frame,
                        no_helmet=no_helmet,
                        no_vest=no_vest,
                        no_glasses=no_glasses,
                        no_mask=no_mask,
                        person_detected=person_detected,
                        vehicle_detected=vehicle_detected,
                        location=active_location,
                        camera_id=active_camera_id or None,
                        camera_name=active_camera_name or None,
                        zone_name=save_zone_name,
                        area_rule=save_area_rule,
                    )
                    if vehicle_detected:
                        vtype = VEHICLE_DETECTED_VIOLATION_LABEL
                    elif person_detected:
                        vtype = PERSON_DETECTED_VIOLATION_LABEL
                    else:
                        vtype = "PPE violation"
                    print(f"{vtype} saved: {basename} ({dt_str})")
                    if persons_to_register:
                        print(f"  New person track(s) this snapshot: {len(persons_to_register)}")
                    last_violation_save_time = time.time()
                    segment_last_save_time = loop_now
                    if person_violation:
                        if not ppe_violation_locked:
                            print(
                                "PPE violation locked — no more alerts for this person "
                                f"until they leave the frame for {person_left_sec:g}s."
                            )
                        ppe_violation_locked = True
                        last_person_scene_save_time = time.time()
                        if is_recorded_file and ONE_PPE_SNAPSHOT_PER_VIDEO_FILE:
                            file_ppe_snapshot_saved = True
                    if vehicle_detected:
                        segment_vehicle_saves += 1
                        last_vehicle_save_time = loop_now
                        if is_recorded_file and ONE_PPE_SNAPSHOT_PER_VIDEO_FILE:
                            file_vehicle_snapshot_saved = True
                        vehicle_presence_state["reported"] = True
                        primary_vehicle = get_primary_vehicle_detection(results)
                        if primary_vehicle:
                            reported_vehicles.append({
                                "last_seen": time.time(),
                                "box": primary_vehicle["box"],
                                "confidence": primary_vehicle["confidence"],
                            })
                    if person_violation:
                        mark_reported = expand_persons_near_anchors(
                            persons_to_register or relevant_persons or all_persons,
                            relevant_persons or all_persons,
                            w, h,
                            SAME_PERSON_THRESHOLD,
                        )
                    elif person_detected and relevant_persons:
                        mark_reported = list(relevant_persons)
                    else:
                        mark_reported = expand_persons_near_anchors(
                            persons_to_register,
                            relevant_persons or all_persons,
                            w, h,
                            SAME_PERSON_THRESHOLD,
                        )
                    if mark_reported:
                        register_reported_persons(
                            mark_reported,
                            reported_persons,
                            w, h,
                            SAME_PERSON_THRESHOLD,
                            person_left_sec,
                        )
                    if clip_post_state["queue"] is None and len(clip_buffer) > 0:
                        from services import violations_log as vlog
                        pre_frames = list(clip_buffer)
                        clip_path = os.path.join(vlog.VIOLATIONS_DIR, clip_basename)
                        os.makedirs(vlog.VIOLATIONS_DIR, exist_ok=True)
                        post_q = queue.Queue(maxsize=0)
                        clip_post_state["queue"] = post_q
                        clip_post_state["end_time"] = time.time() + CLIP_POST_SEC
                        clip_post_state["last_put"] = time.time()
                        fh, fw = annotated_frame.shape[:2]
                        t = threading.Thread(
                            target=_write_clip_thread,
                            args=(pre_frames, clip_path, post_q, fw, fh, CLIP_FPS, CLIP_POST_SEC, basename, clip_basename),
                            daemon=True,
                        )
                        t.start()
                    try:
                        from services import alert_escalation, email_alert
                        if (
                            ENABLE_EMAIL_ALERTS
                            and email_alert.is_email_configured()
                            and email_alert.camera_sends_email_alerts(
                                active_camera_id, active_camera_name
                            )
                            and (time.time() - last_email_time) >= EMAIL_COOLDOWN_SEC
                        ):
                            tags = []
                            if vehicle_detected:
                                tags.append(VEHICLE_DETECTED_VIOLATION_LABEL)
                            if person_detected:
                                tags.append(PERSON_DETECTED_VIOLATION_LABEL)
                            if no_helmet:
                                tags.append("No Helmet")
                            if no_vest:
                                tags.append("No Vest")
                            if no_glasses:
                                tags.append("No Glasses")
                            if no_mask:
                                tags.append("No Mask")
                            email_primary = (
                                get_primary_person_detection(results)
                                if has_person
                                else None
                            )
                            email_areas = format_violation_area_names(
                                camera_areas,
                                zone_w,
                                zone_h,
                                results,
                                email_primary,
                                vehicle_detected=vehicle_detected,
                                person_detected=person_detected,
                                ppe_violation=any(
                                    [no_helmet, no_vest, no_glasses, no_mask]
                                ),
                            )
                            zone_id = ""
                            if active_camera_id:
                                try:
                                    from services import camera_policies as cam_policies
                                    cam_rec = cam_policies.get_camera(active_camera_id)
                                    if cam_rec:
                                        zone_id = (cam_rec.get("location_area_id") or "").strip()
                                except Exception:
                                    pass
                            violation_id = ""
                            try:
                                from services import violations_log as vlog

                                vrow = vlog.get_violation_by_file(basename)
                                if vrow:
                                    violation_id = (vrow.get("id") or "").strip()
                            except Exception:
                                pass
                            alert_escalation.enqueue_hierarchical_alert(
                                path,
                                violation_tags=tags or ["Violation"],
                                location=active_location,
                                datetime_str=dt_str,
                                camera_name=active_camera_name,
                                camera_id=active_camera_id or None,
                                area_names=email_areas,
                                image_basename=basename,
                                zone_id=zone_id,
                                violation_id=violation_id or None,
                            )
                            last_email_time = time.time()
                    except Exception as email_exc:
                        print(f"Email alert error: {email_exc}")

            # Calculate and display FPS
            fps_frame_count += 1
            if fps_frame_count % 30 == 0:
                elapsed = time.time() - fps_start_time
                fps = 30 / elapsed if elapsed > 0 else 0
                print(f"Processing at {fps:.1f} FPS (Frame {frame_count})")
                fps_start_time = time.time()

            if gui_available:
                # Draw quit hint on frame (top-left)
                cv2.putText(annotated_frame, "Press Q or Esc to quit", (10, 30),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                display_frame = annotated_frame
                screen_size = _get_screen_size()
                if screen_size:
                    screen_w, screen_h = screen_size
                    # Keep margins so taskbar/title bar do not crop the video.
                    display_frame = _resize_for_display(
                        annotated_frame,
                        max_w=max(320, screen_w - 120),
                        max_h=max(240, screen_h - 180),
                    )
                cv2.imshow("PPE Detection System", display_frame)
                key = cv2.waitKey(wait_ms)
                if key != -1:
                    key = key & 0xFF
                    if key == ord("q") or key == ord("Q") or key == 27:  # 27 = Esc
                        print("Quit key pressed. Stopping...")
                        run_control["stop"] = True
                        break
            else:
                if SAVE_OUTPUT_FRAMES:
                    filename = save_frame(annotated_frame, frame_count)
                    if frame_count % 30 == 0:
                        print(f"Saved frame {frame_count} to {filename}. Press Ctrl+C to stop.")
                elif frame_count % 30 == 0:
                    print(f"Processing frame {frame_count}. Press Ctrl+C to stop.")
                time.sleep(0.033)

            frame_count += 1

    except KeyboardInterrupt:
        run_control["stop"] = True
        print("\nInterrupted by user (Ctrl+C).")

    try:
        capture.release()
    except Exception:
        pass
    if gui_available:
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass

    print(f"\nProcessing complete. Processed {frame_count} frames.")
    if not gui_available and SAVE_OUTPUT_FRAMES:
        print(f"All frames saved to 'output_frames' directory.")
    return True
