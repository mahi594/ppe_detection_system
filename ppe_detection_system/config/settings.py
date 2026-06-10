# Video input: use one of the following:
# - Integer: camera index (0 = default webcam, 1 = first USB, etc.)
# - URL string: IP/CCTV stream e.g. "http://192.168.1.214:4747/mjpegfeed"
# - File path: recorded footage e.g. "recorded_footage.mp4" or "videos/camera_recording.mp4"
VIDEO_SOURCE = r"C:\Users\Mahi Agrawal\Downloads\sample_video4.mp4"  # recorded video file (place your .mp4/.avi in project folder or use full path)
# Location name for this camera/source (used for filtering by user-assigned locations)
LOCATION_NAME = "Main Gate"

# Demo cameras for parallel processing (run: python run_demo_cameras.py)
# Each entry = one process. Use a unique location_name per video.
DEMO_CAMERAS = [
    {
        "name": "Camera 1",
        "location_name": "Site A",
        "source": r"C:\Users\Mahi Agrawal\Downloads\sample_video7.mp4",
    },
    {
        "name": "Camera 2",
        "location_name": "Site B",
        "source": r"C:\Users\Mahi Agrawal\Downloads\sample_video6.mp4",
    },
    {
        "name": "Camera 3",
        "location_name": "Site C",
        "source": r"C:\Users\Mahi Agrawal\Downloads\sample_video4.mp4",
    },
]

# run_demo_cameras.py: True = all camera videos at once (default).
# False = one camera at a time (slower, uses less CPU).
PARALLEL_CAMERA_WORKERS = True

# Lowering this helps catch more misses (esp. helmet) but can increase noise.
# Keep it modest on CPU, and rely on the confirmation logic in detection/ppe_rules.py.
CONFIDENCE_THRESHOLD = 0.35

# Accuracy tuning (CPU-friendly)
# - Per-class minimum confidence: ignore weak/noisy "no_*" detections.
# - Multi-frame confirmation: violation must persist across a few frames (reduces flicker).

# Minimum confidence to treat a detection as a "person" for gating/tracking logic.
PERSON_MIN_CONFIDENCE = 0.35

# Minimum confidence to accept each violation label from the model.
NO_HELMET_MIN_CONFIDENCE = 0.45
NO_VEST_MIN_CONFIDENCE = 0.45
NO_MASK_MIN_CONFIDENCE = 0.45
NO_GLASSES_MIN_CONFIDENCE = 0.45

# Multi-frame confirmation (N-of-M frames)
HELMET_CONFIRM_WINDOW_FRAMES = 5
HELMET_CONFIRM_REQUIRED_FRAMES = 3
VEST_CONFIRM_WINDOW_FRAMES = 5
VEST_CONFIRM_REQUIRED_FRAMES = 3
MASK_CONFIRM_WINDOW_FRAMES = 5
MASK_CONFIRM_REQUIRED_FRAMES = 3
GLASSES_CONFIRM_WINDOW_FRAMES = 5
GLASSES_CONFIRM_REQUIRED_FRAMES = 3


# Hardhat validation:
# Some PPE models can mistake bald heads / skin-colored regions for a hardhat.
# These heuristics are conservative and only override a hardhat detection when
# it overlaps the top of a detected person's box and the ROI looks strongly like skin.
ENABLE_HELMET_COLOR_HEURISTIC = True
HARDHAT_MIN_CONFIDENCE = 0.6
HARDHAT_HEAD_REGION_RATIO = 0.35
HARDHAT_HEAD_OVERLAP_THRESHOLD = 0.5
HARDHAT_SKIN_RATIO_THRESHOLD = 0.45
HARDHAT_MAX_MEAN_SATURATION = 0.35

# Set to True to send email alerts on violations (requires .env configured)
ENABLE_EMAIL_ALERTS = True
# Minimum seconds between email alerts (avoid spam)
EMAIL_COOLDOWN_SEC = 60
# Cameras that send email (names or ids, case-insensitive). Empty list = all cameras.
# Override via .env EMAIL_ALERT_CAMERAS=camera 2,cam_xxx (comma-separated).
EMAIL_ALERT_CAMERAS = ["camera 2"]

# Per-person snapshots: one violation image per person until they leave the frame.
# Distance as fraction of min(frame width, height) to treat detections as the same person.
# Higher = more movement allowed before treating as a different person.
SAME_PERSON_THRESHOLD = 0.50
# After a violation snapshot, treat detections within this distance as the same person
# (even if they walked across the frame) until they leave for PERSON_LEFT_FRAME_SEC_*.
VIOLATION_LOCK_DISTANCE_FRAC = 0.85
# Live stream: no one visible this many seconds before any person can be reported again.
PERSON_LEFT_FRAME_SEC = 25
# Recorded .mp4: a person must be gone this many seconds of video before they can get a new snapshot.
PERSON_LEFT_FRAME_SEC_FILE = 12.0
# Demo video files play once (no loop). At most one PPE snapshot per file per run.
ONE_PPE_SNAPSHOT_PER_VIDEO_FILE = False
REPORTED_PERSON_IOU_THRESHOLD = 0.18
# Min center distance (fraction of frame) before a person counts as someone new on screen.
NEW_PERSON_MIN_DISTANCE_FRAC = 0.35
# Stitched multi-clip videos: scene breaks reset vehicle dedup only (not per-person memory).
# Per-person violations reset only when the monitored zone is empty for PERSON_LEFT_FRAME_SEC_*.
ENABLE_SCENE_BREAK_RESET = True
SCENE_BREAK_NO_PERSON_SEC = 2.0
# Scene-break gaps do NOT clear reported persons — avoids repeat alerts in the same scene.
CLEAR_REPORTED_PERSONS_ON_SCENE_BREAK = False
# Visual cut reset often causes repeat vehicle/machinery alerts on the same scene — off by default.
ENABLE_SCENE_BREAK_VISUAL_RESET = False
SCENE_BREAK_VISUAL_CORRELATION = 0.30
# Min seconds between saves for the same scene (bypassed when a new person violates).
SCENE_MIN_SECONDS_BETWEEN_SAVES = 4
# At most one "Vehicle detected" snapshot per scene segment (same loader/saw not repeated).
SEGMENT_MAX_VEHICLE_VIOLATIONS = 1
# Extra guard between person snapshots when no new unreported person is present.
PERSON_SCENE_COOLDOWN_SEC = 3
# True: one snapshot per violating person; new snapshot only for a new person after the prior left the frame.
PER_PERSON_VIOLATION_TRACKING = True
REPORTED_PERSON_DUPLICATE_IOU_THRESHOLD = 0.7
# Same-vehicle dedup: prevent repeated snapshots for the same moving vehicle.
SAME_VEHICLE_THRESHOLD = 0.25
VEHICLE_LEFT_FRAME_SEC = 10

# Clip recording: 1 min before + 1 min after violation (saved with violation, viewable on dashboard)
CLIP_FPS = 5
CLIP_PRE_SEC = 60   # seconds of video to keep before violation
CLIP_POST_SEC = 60  # seconds to record after violation
