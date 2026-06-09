# PPE Detection System — Project Documentation

A Python application that monitors video feeds for **PPE violations** (no helmet, vest, mask, or glasses), saves evidence (snapshot + clip), exposes a **role-based web dashboard**, and sends optional **email alerts**.

---

## Table of contents

1. [What the system does](#what-the-system-does)
2. [Tech stack](#tech-stack)
3. [Dependencies](#dependencies)
4. [Architecture overview](#architecture-overview)
5. [Folder structure](#folder-structure)
6. [Entry points](#entry-points)
7. [Module guide](#module-guide)
8. [Configuration](#configuration)
9. [Data storage](#data-storage)
10. [Setup & run](#setup--run)
11. [Scripts reference](#scripts-reference)
12. [Dashboard pages & API](#dashboard-pages--api)
13. [Default users & roles](#default-users--roles)
14. [Related docs](#related-docs)

---

## What the system does

| Capability | Description |
|------------|-------------|
| **Detection** | Runs YOLOv8 on live webcam, IP/MJPEG stream, or video file |
| **PPE rules** | Flags missing helmet, vest, mask, glasses with multi-frame confirmation to reduce false alarms |
| **Zones** | Per-camera areas with rules: PPE violation, person in restricted area, vehicle detected |
| **Dedup** | Same person / vehicle not reported repeatedly while still in frame |
| **Evidence** | Saves annotated snapshot + ~1 min before/after video clip per violation |
| **Dashboard** | Login, KPIs, violation table, camera detail, admin setup pages |
| **Alerts** | Optional SMTP email with snapshot attachment (filterable by camera) |
| **Multi-camera** | Parallel or sequential processing of multiple registered cameras |

---

## Tech stack

| Layer | Technology | Role |
|-------|------------|------|
| **Language** | Python 3 | Entire backend |
| **AI model** | YOLOv8 (Ultralytics) | Object / PPE detection |
| **Deep learning** | PyTorch | Model inference |
| **Computer vision** | OpenCV | Frames, display, fallback video encoding |
| **Numerics** | NumPy | Image arrays, heuristics |
| **Web server** | Flask + Blueprints | Dashboard, REST API, sessions |
| **Frontend** | HTML, CSS, JavaScript (vanilla) | Dashboard pages in `frontend/` |
| **Database** | SQLite | Violation metadata and image blobs |
| **Config files** | JSON | Users, cameras, locations, notification state |
| **Video encoding** | FFmpeg (via imageio-ffmpeg) | Browser-compatible H.264 clips |
| **Email** | SMTP (smtplib) | Violation alerts |
| **Secrets** | python-dotenv | `.env` for SMTP credentials |
| **HTTP** | requests | IP camera streams, model download |

**Not used:** React/Vue, FastAPI, PostgreSQL/MongoDB, Docker (in repo), mobile app.

**Why Flask (not FastAPI):** The dashboard is a session-based web app (HTML pages + cookie login + file serving). Flask fits that pattern; detection runs separately in `detection/`.

---

## Dependencies

Install from the project root:

```bash
pip install -r requirements.txt
```

| Package | Version | Purpose |
|---------|---------|---------|
| `ultralytics` | ≥ 8.0.196 | YOLOv8 load, inference, training API |
| `torch` | ≥ 2.0.0 | PyTorch backend for YOLO |
| `opencv-python` | latest | Video capture, image I/O, GUI preview |
| `numpy` | latest | Array operations |
| `flask` | latest | Web dashboard and API |
| `requests` | latest | HTTP streams, downloads |
| `python-dotenv` | latest | Load `.env` for email settings |
| `imageio-ffmpeg` | latest | Bundled FFmpeg for H.264 clips |
| `huggingface_hub` | latest | Optional model download from Hugging Face |

**System (optional but recommended):**

- **FFmpeg** on PATH — clip re-encoding (`scripts/reencode_violation_clips.py`); `imageio-ffmpeg` covers most cases
- **Webcam / IP camera / video files** — as configured in `config/settings.py`

---

## Architecture overview

```
                    ┌─────────────────────────────────────────┐
                    │           config/settings.py            │
                    │     (thresholds, demo cameras, email)   │
                    └─────────────────┬───────────────────────┘
                                      │
         ┌────────────────────────────┼────────────────────────────┐
         │                            │                            │
         ▼                            ▼                            ▼
┌─────────────────┐        ┌─────────────────┐        ┌─────────────────┐
│   detection/    │        │    services/    │        │      web/       │
│  YOLO pipeline  │───────▶│  SQLite, JSON   │◀───────│  Flask dashboard│
│  zones, clips   │        │  users, email   │        │  routes + HTML  │
└────────┬────────┘        └────────┬────────┘        └────────┬────────┘
         │                          │                          │
         │ app.py                   │ server.py                │
         ▼                          ▼                          ▼
   python app.py              violations/                  Browser
   scripts/run_demo_          data/                        :5000
   cameras.py
```

**Two main processes:**

1. **Detection** (`app.py` or `scripts/run_demo_cameras.py`) — reads video, runs YOLO, writes to `violations/` and SQLite.
2. **Dashboard** (`server.py`) — serves UI and API; reads the same `violations/` and `data/` stores.

They can run in separate terminals; the dashboard syncs new files from disk periodically.

---

## Folder structure

```
ppe_detection_system/
│
├── app.py                 # Entry: single-source PPE detection
├── server.py              # Entry: Flask dashboard
├── paths.py               # PROJECT_ROOT, DATA_DIR, VIOLATIONS_DIR, MODEL_PATH, etc.
├── requirements.txt
├── .env.example           # Email SMTP template
├── .env                   # Your secrets (not committed)
│
├── config/
│   ├── __init__.py        # Re-exports settings
│   └── settings.py        # All detection & runtime tuning constants
│
├── detection/             # Real-time computer vision pipeline
│   ├── model_loader.py    # Ultralytics / PyTorch 2.6+ compatibility
│   ├── constants.py       # Class name maps, violation labels
│   ├── geometry.py        # Bounding-box overlap, head/torso regions
│   ├── detections.py      # Extract persons, vehicles from YOLO results
│   ├── ppe_rules.py       # Helmet/vest/mask/glasses logic per person
│   ├── zones.py           # Camera area rules (PPE / restricted / vehicle)
│   ├── tracking.py        # Same-person / same-vehicle deduplication
│   ├── scene.py           # Scene-break detection (multi-clip videos)
│   ├── snapshots.py       # Save violation JPG + DB row
│   ├── clips.py           # Record pre/post violation MP4 (ffmpeg)
│   ├── video_source.py    # Webcam, file, IP/MJPEG stream access
│   ├── display.py         # OpenCV GUI helpers
│   └── runner.py          # main() — orchestrates the detection loop
│
├── services/              # Business logic & persistence
│   ├── violations_log.py  # SQLite violations store, disk sync, KPIs
│   ├── camera_policies.py # Cameras, areas, active zone, rule types
│   ├── location_policies.py # Locations and location-area templates
│   ├── camera_detail_prefs.py # Hide/clear snapshots on camera detail page
│   ├── users.py           # Login, password hash, role locations
│   ├── notifications_store.py # Remarks and read state per user
│   └── email_alert.py     # SMTP send, camera allowlist, attachments
│
├── frontend/              # Dashboard UI (HTML/CSS/JS)
│   ├── login.html
│   ├── ppe.html           # Main dashboard (dashboard-v2)
│   ├── dashboard.html
│   ├── camera_setup.html
│   └── location_setup.html
│
├── web/                   # Flask backend only (routes + app factory)
│   ├── app.py
│   ├── auth_helpers.py
│   └── routes/
│       ├── auth.py
│       ├── pages.py
│       ├── violations.py
│       ├── cameras.py
│       ├── locations.py
│       └── notifications.py
│
├── scripts/               # CLI utilities
│   ├── run_demo_cameras.py    # Multi-camera detection worker
│   ├── send_test_email.py     # Test SMTP with real snapshot
│   ├── reencode_violation_clips.py # Fix clip codecs for browser
│   ├── download_model.py      # Download best.pt
│   └── train_ppe.py           # Fine-tune YOLO on custom dataset
│
├── data/                  # JSON persistence (created/updated at runtime)
│   ├── users.json
│   ├── camera_policies.json
│   ├── camera_detail_prefs.json
│   ├── locations.json
│   ├── sites_areas.json
│   └── notifications_read.json
│
├── violations/            # Runtime evidence (gitignored content)
│   ├── violations.db      # SQLite metadata + image blobs
│   ├── violation_*.jpg    # Snapshot files
│   └── violation_*_clip.mp4
│
├── models/
│   └── best.pt            # YOLOv8 PPE weights (you provide or download)
│
└── training/              # Optional dataset YAML examples
    └── ppe_finetune.yaml.example
```

---

## Entry points

| File | Command | What it runs |
|------|---------|--------------|
| `app.py` | `python app.py` | Single camera/source from `config/settings.py` |
| `server.py` | `python server.py` | Dashboard at http://127.0.0.1:5000 |
| `scripts/run_demo_cameras.py` | `python scripts/run_demo_cameras.py` | All cameras from Camera Setup |
| `scripts/send_test_email.py` | `python scripts/send_test_email.py` | Test email with latest snapshot |
| `scripts/download_model.py` | `python scripts/download_model.py` | Download `models/best.pt` |
| `scripts/train_ppe.py` | `python scripts/train_ppe.py --data ...` | Fine-tune model |
| `scripts/reencode_violation_clips.py` | `python scripts/reencode_violation_clips.py` | Re-encode clips to H.264 |

Always run commands from the **`ppe_detection_system/`** directory (where `app.py` lives).

---

## Module guide

### `detection/` — computer vision pipeline

| Module | Responsibility |
|--------|----------------|
| `model_loader.py` | Patches legacy Ultralytics checkpoints; PyTorch `weights_only` fix |
| `constants.py` | Maps model labels (e.g. `NO-Hardhat`) to internal violation flags |
| `geometry.py` | IoU, overlap, head/torso/face regions on person boxes |
| `detections.py` | Parse YOLO output; list persons and vehicles in frame |
| `ppe_rules.py` | Per-person PPE checks, helmet color heuristic, frame-level aggregation |
| `zones.py` | Which rule applies inside each drawn camera zone |
| `tracking.py` | Avoid duplicate alerts for the same person or vehicle |
| `scene.py` | Reset tracking on scene cuts in stitched videos |
| `snapshots.py` | Write JPG, overlay tags, insert row via `services/violations_log` |
| `clips.py` | Background thread: 1 min before + 1 min after clip |
| `video_source.py` | OpenCV + HTTP MJPEG fallback for IP cameras |
| `display.py` | Optional live preview window |
| `runner.py` | **`main()`** — open source → loop → infer → save → email |

### `services/` — data and business rules

| Module | Responsibility |
|--------|----------------|
| `violations_log.py` | SQLite CRUD, KPIs, sync JPGs from disk, serve image blobs |
| `camera_policies.py` | Register cameras, video paths, detection areas, active zone |
| `location_policies.py` | Site locations and reusable area templates |
| `camera_detail_prefs.py` | Per-camera “hide” and “clear detail” without deleting DB rows |
| `users.py` | Authentication and location-scoped access |
| `notifications_store.py` | Supervisor remarks on violations |
| `email_alert.py` | Non-blocking SMTP with snapshot attachment |

### `web/` — dashboard

| Module | Responsibility |
|--------|----------------|
| `app.py` | Create Flask app, register blueprints, startup DB sync |
| `routes/auth.py` | Login session, redirect to dashboard |
| `routes/pages.py` | Serve pages from `frontend/` |
| `routes/violations.py` | `/api/violations`, `/api/kpis`, serve `/violations/<file>` |
| `routes/cameras.py` | Camera setup API, `/camera-media/<id>` |
| `routes/locations.py` | Location setup API |
| `routes/notifications.py` | Review queue and remarks |

---

## Configuration

### `config/settings.py`

Main tuning file. Key groups:

| Group | Examples | Purpose |
|-------|----------|---------|
| **Video source** | `VIDEO_SOURCE`, `LOCATION_NAME`, `DEMO_CAMERAS` | Default camera and demo seed data |
| **Model thresholds** | `CONFIDENCE_THRESHOLD`, `NO_HELMET_MIN_CONFIDENCE` | Sensitivity vs noise |
| **Confirmation** | `HELMET_CONFIRM_REQUIRED_FRAMES` | Violation must persist N of M frames |
| **Helmet heuristic** | `ENABLE_HELMET_COLOR_HEURISTIC` | Reduce bald-head false hardhat |
| **Tracking** | `SAME_PERSON_THRESHOLD`, `PERSON_LEFT_FRAME_SEC` | Dedup and re-report timing |
| **Clips** | `CLIP_PRE_SEC`, `CLIP_POST_SEC`, `CLIP_FPS` | Evidence video length |
| **Email flags** | `ENABLE_EMAIL_ALERTS`, `EMAIL_ALERT_CAMERAS` | Which cameras trigger mail |

Import in code: `from config.settings import VIDEO_SOURCE` or `from config import VIDEO_SOURCE`.

### `.env` (email)

Copy `.env.example` to `.env`:

```env
SENDER_EMAIL=your_email@gmail.com
RECEIVER_EMAIL=receiver@example.com
EMAIL_PASSWORD=your_app_password
# Optional: EMAIL_ALERT_CAMERAS=camera 2
# Optional: FLASK_SECRET_KEY=change-me-in-production
```

### `paths.py`

Central paths so modules work regardless of subfolder:

- `PROJECT_ROOT` — folder containing `app.py`
- `DATA_DIR`, `VIOLATIONS_DIR`, `MODELS_DIR`, `MODEL_PATH`, `ENV_PATH`, `FRONTEND_DIR`

---

## Data storage

| Location | Format | Contents |
|----------|--------|----------|
| `violations/violations.db` | SQLite | Violation rows, image blobs, metadata, process category |
| `violations/*.jpg` | JPEG | Snapshot files (also synced into DB) |
| `violations/*_clip.mp4` | MP4 | Pre/post violation clips |
| `data/users.json` | JSON | Usernames, password hashes, roles, locations |
| `data/camera_policies.json` | JSON | Cameras, sources, areas, rules |
| `data/locations.json` | JSON | Location names and area templates |
| `data/camera_detail_prefs.json` | JSON | Hidden snapshots per camera detail view |
| `data/notifications_read.json` | JSON | User remarks / reviewed violations |
| `models/best.pt` | PyTorch | YOLO weights |

---

## Setup & run

### 1. Install

```bash
cd ppe_detection_system
pip install -r requirements.txt
```

### 2. Model

```bash
python scripts/download_model.py
# or place your own weights at models/best.pt
```

### 3. Configure source

Edit `config/settings.py`:

```python
VIDEO_SOURCE = 0                              # webcam
# VIDEO_SOURCE = "http://192.168.1.10/video"  # IP camera
# VIDEO_SOURCE = r"C:\path\to\video.mp4"      # file
LOCATION_NAME = "Main Gate"
```

### 4. Run detection

```bash
python app.py
```

Press **Q** or **Esc** in the preview window to quit (if GUI available).

### 5. Run dashboard

```bash
python server.py
```

Open http://127.0.0.1:5000 — login → **dashboard-v2**.

### 6. Multi-camera (recommended for demos)

Terminal 1: `python server.py`  
Terminal 2: `python scripts/run_demo_cameras.py`

Configure cameras in **Camera Setup** (admin) or seed from `DEMO_CAMERAS` on first run.

---

## Scripts reference

| Script | When to use |
|--------|-------------|
| `run_demo_cameras.py` | Production-style run over all registered cameras; `--camera "camera 2"` for one; `--sequential` for lower CPU |
| `send_test_email.py` | Verify SMTP after setting `.env` |
| `download_model.py` | First-time model setup |
| `train_ppe.py` | Fine-tune on custom bald-head / hardhat data (see TRAINING.md) |
| `reencode_violation_clips.py` | Fix old clips that don’t play in Chrome |

---

## Dashboard pages & API

### Pages

| URL | Access | Description |
|-----|--------|-------------|
| `/login` | Public | Login form |
| `/dashboard-v2` | All users | Main PPE dashboard (`ppe.html`) |
| `/dashboard` | All users | Legacy dashboard |
| `/camera-setup` | Admin | Add cameras, zones, video paths |
| `/location-setup` | Admin | Locations and area templates |

### API (sample)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/me` | GET | Current user |
| `/api/kpis` | GET | Violation counts by type |
| `/api/violations` | GET | Filtered violation list |
| `/api/violations/delete` | POST | Delete snapshots |
| `/api/camera-policies/cameras` | GET/POST | List/save cameras |
| `/api/locations` | GET/POST | List/save locations |
| `/api/notifications/submit_remarks` | POST | Mark violation reviewed |
| `/violations/<filename>` | GET | Snapshot or clip file |

Non-admin users only see violations for their assigned **locations**.

---

## Default users & roles

Created automatically in `data/users.json` on first login:

| Username | Password | Role | Locations |
|----------|----------|------|-----------|
| admin | admin | admin | All sites |
| supervisor | supervisor | supervisor | Main Gate, Site A |
| viewer | viewer | viewer | Main Gate |

**Change these before production.**

---

## Related docs

| File | Topic |
|------|-------|
| [TRAINING.md](TRAINING.md) | Dataset labeling, fine-tuning YOLO for hardhat false positives |
| [.env.example](.env.example) | Email and SMTP options |
| [../README.md](../README.md) | Repository-level quick start |

---

## Troubleshooting

| Issue | Check |
|-------|--------|
| Model not found | `models/best.pt` exists; run from `ppe_detection_system/` |
| Dashboard empty | Run detection first; wait for disk sync; refresh dashboard |
| Email fails | `.env` credentials; Gmail App Password; run `send_test_email.py` |
| Clips black in browser | Run `reencode_violation_clips.py`; ensure `imageio-ffmpeg` installed |
| IP camera won’t open | Test URL in browser; try MJPEG path in `video_source.py` |
| OpenMP / PyTorch warning on Windows | Set `KMP_DUPLICATE_LIB_OK=TRUE` if needed |

---

## Summary

This project splits **detection** (YOLO + OpenCV in `detection/`), **persistence** (SQLite + JSON in `services/`), and **UI** (Flask in `web/`). Run `app.py` or `scripts/run_demo_cameras.py` to detect; run `server.py` to review. Configure behavior in `config/settings.py` and `.env`; store evidence under `violations/` and configuration under `data/`.
