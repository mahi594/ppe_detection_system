# PPE Detection System

Real-time **Personal Protective Equipment (PPE) monitoring** for construction and industrial sites. Uses **YOLOv8** to detect missing helmets, vests, masks, and glasses from webcam, IP camera, or video files. Violations are saved with snapshots and clips, reviewed on a **FastAPI web dashboard**, and sent via **hierarchical email alerts** to assigned users.

---

## Table of contents

1. [Quick start](#quick-start)
2. [What the system does](#what-the-system-does)
3. [Tech stack](#tech-stack)
4. [Project structure](#project-structure)
5. [Setup & run](#setup--run)
6. [Configuration](#configuration)
7. [Scripts](#scripts)
8. [Dashboard pages & API](#dashboard-pages--api)
9. [Default users & roles](#default-users--roles)
10. [Data storage](#data-storage)
11. [Troubleshooting](#troubleshooting)
12. [Related docs](#related-docs)

---

## Quick start

All commands run from the **`ppe_detection_system/`** app folder (where `app.py` and `server.py` live).

```bash
cd ppe_detection_system
pip install -r requirements.txt
python backend/scripts/download_model.py
```

**Terminal 1 — dashboard**

```bash
python server.py
```

Open http://127.0.0.1:5000 — login: `admin` / `admin` (change before production).

**Terminal 2 — detection (all cameras from Camera Setup)**

```bash
python backend/scripts/run_demo_cameras.py
```

Or single-source detection: `python app.py`

---

## What the system does

| Capability | Description |
|------------|-------------|
| **Detection** | YOLOv8 on webcam, IP/MJPEG stream, RTSP, or video file |
| **PPE rules** | Flags missing helmet, vest, mask, glasses with multi-frame confirmation |
| **Zones** | Per-camera polygon areas: PPE violation, person in restricted area, vehicle detected |
| **Dedup** | Same person / vehicle not re-reported while still in frame |
| **Evidence** | Annotated snapshot + raw frame + ~1 min before/after video clip |
| **Dashboard** | KPIs, violation lookup, camera detail, filters, saved filters |
| **Email alerts** | Hierarchical L1/L2/L3 escalation to users assigned per camera |
| **Multi-camera** | Parallel or sequential processing of registered cameras |

---

## Tech stack

| Layer | Technology |
|-------|------------|
| Backend | Python 3, FastAPI, SQLite |
| AI | YOLOv8 (Ultralytics), PyTorch |
| Vision | OpenCV, NumPy |
| Frontend | HTML, CSS, vanilla JavaScript |
| Clips | FFmpeg via `imageio-ffmpeg` |
| Email | SMTP (`python-dotenv` for `.env`) |

---

## Project structure

```
ppe_detection_system/              ← run all commands from here
│
├── app.py                         # Entry: single-source PPE detection
├── server.py                      # Entry: FastAPI dashboard (uvicorn)
├── requirements.txt
├── .env / .env.example            # SMTP and secrets
├── TRAINING.md                    # Fine-tuning guide
│
├── backend/                       # All Python code
│   ├── paths.py                   # PROJECT_ROOT, data/, models/, frontend/
│   ├── bounds.py                  # Zone bounds helpers
│   ├── detection_areas.py         # Polygon zone helpers
│   ├── config/settings.py         # Detection thresholds & tuning
│   ├── detection/                 # YOLO pipeline (runner.py, clips, snapshots, …)
│   ├── services/                  # SQLite, cameras, users, email, escalation
│   ├── web/                       # FastAPI app + API routes
│   └── scripts/                   # CLI utilities
│
├── frontend/                      # Dashboard UI
│   ├── pages/                     # HTML (login, ppe, camera_setup, …)
│   └── static/js/common.js        # Shared sidebar & helpers
│
├── data/                          # JSON config (users, cameras, locations)
├── violations/                    # SQLite DB + snapshot/clip files
├── models/best.pt                 # YOLO weights
└── training/                      # Dataset YAML examples
```

**Where to edit**

| Task | Location |
|------|----------|
| Dashboard page | `frontend/pages/` |
| Shared JS / sidebar | `frontend/static/js/common.js` |
| API route | `backend/web/routes/` |
| Camera / zone / user logic | `backend/services/` |
| Detection tuning | `backend/config/settings.py` |
| Detection pipeline | `backend/detection/` |

### Architecture

```
backend/config/settings.py
         │
    ┌────┴────┬────────────┐
    ▼         ▼            ▼
detection/  services/    web/
(YOLO)      (SQLite,     (FastAPI
            JSON, email)  + serves UI)
    │         │            │
    └────┬────┴────────────┘
         ▼
   violations/ + data/
         ▲
   app.py / backend/scripts/run_demo_cameras.py
         │
   server.py → browser :5000
```

Two processes: **detection** writes violations; **dashboard** reads them. They share `violations/` and `data/`.

---

## Setup & run

### 1. Install dependencies

```bash
cd ppe_detection_system
pip install -r requirements.txt
```

### 2. Download or place model

```bash
python backend/scripts/download_model.py
# or copy your weights to models/best.pt
```

### 3. Configure video source (optional for `app.py`)

Edit `backend/config/settings.py`:

```python
VIDEO_SOURCE = 0                              # webcam
# VIDEO_SOURCE = "http://192.168.1.10/video"  # IP camera
# VIDEO_SOURCE = r"C:\path\to\video.mp4"      # file
LOCATION_NAME = "Main Gate"
```

For production, configure cameras in the dashboard under **Camera Setup** instead.

### 4. Email (optional)

```bash
cp .env.example .env   # Windows: copy .env.example .env
```

Set `SENDER_EMAIL`, `EMAIL_PASSWORD`, and `DASHBOARD_BASE_URL` in `.env`. Violation alerts go to users assigned in **User Assignment** (L1/L2/L3), not a single receiver address.

Test SMTP:

```bash
python backend/scripts/send_test_email.py
```

### 5. Typical workflow

| Step | Command / action |
|------|------------------|
| 1 | `python server.py` |
| 2 | `python backend/scripts/run_demo_cameras.py` |
| 3 | Browser → `/dashboard-v2` — review violations |
| 4 | `/location-setup` → `/camera-setup` — configure zones (admin) |
| 5 | `/user-management` — assign alert recipients |

---

## Configuration

### `backend/config/settings.py`

| Group | Examples | Purpose |
|-------|----------|---------|
| Video | `VIDEO_SOURCE`, `DEMO_CAMERAS` | Default source and demo seed |
| Thresholds | `CONFIDENCE_THRESHOLD`, `NO_HELMET_MIN_CONFIDENCE` | Sensitivity |
| Confirmation | `HELMET_CONFIRM_REQUIRED_FRAMES` | Reduce false alarms |
| Tracking | `PERSON_LEFT_FRAME_SEC`, `VEHICLE_RE_ALERT_SEC` | Dedup / re-alert timing |
| Clips | `CLIP_PRE_SEC`, `CLIP_POST_SEC` | Evidence video length |
| Escalation | `ALERT_ESCALATION_DELAY_SEC` | Time between L1/L2/L3 emails |

### `.env`

See `.env.example` for SMTP, `DASHBOARD_BASE_URL`, `ALERT_ESCALATION_DELAY_SEC`, and optional `EMAIL_ALERT_CAMERAS` filter.

---

## Scripts

All scripts live in `backend/scripts/`:

| Script | Command | Purpose |
|--------|---------|---------|
| Multi-camera | `python backend/scripts/run_demo_cameras.py` | All cameras from Camera Setup |
| Single camera | `python backend/scripts/run_demo_cameras.py --camera "camera 2"` | One camera only |
| Sequential | `python backend/scripts/run_demo_cameras.py --sequential` | Lower CPU usage |
| Test email | `python backend/scripts/send_test_email.py` | Verify SMTP |
| Download model | `python backend/scripts/download_model.py` | Get `models/best.pt` |
| Train | `python backend/scripts/train_ppe.py --data ...` | Fine-tune YOLO (see TRAINING.md) |
| Re-encode clips | `python backend/scripts/reencode_violation_clips.py` | Fix clips that won't play in browser |

---

## Dashboard pages & API

### Pages

| URL | Access | Page file |
|-----|--------|-----------|
| `/login` | Public | `frontend/pages/login.html` |
| `/dashboard-v2` | Logged in | `frontend/pages/ppe.html` (main dashboard) |
| `/camera-setup` | Admin | `frontend/pages/camera_setup.html` |
| `/location-setup` | Admin | `frontend/pages/location_setup.html` |
| `/user-management` | Admin | `frontend/pages/user_management.html` |

### API (sample)

| Endpoint | Description |
|----------|-------------|
| `GET /api/me` | Current user |
| `GET /api/kpis` | Violation counts |
| `GET /api/violations` | Filtered violation list |
| `GET/POST /api/camera-policies/cameras` | Camera CRUD |
| `GET/POST /api/locations` | Location CRUD |
| `GET /violations/<filename>` | Snapshot or clip file |
| `POST /api/escalation/ack-by-token/<token>` | Respond to email alert |

Non-admin users only see violations for their assigned **locations**.

---

## Default users & roles

Seeded in `data/users.json` on first run:

| Username | Password | Role | Notes |
|----------|----------|------|-------|
| admin | admin | system admin | Full access |
| supervisor | supervisor | supervisor | Assigned locations |
| viewer | viewer | viewer | Read-only |

**Change passwords before production.** Set `FLASK_SECRET_KEY` in `.env`.

---

## Data storage

| Location | Contents |
|----------|----------|
| `violations/violations.db` | SQLite — violation metadata, image blobs |
| `violations/*.jpg` | Snapshot files |
| `violations/*_clip.mp4` | Pre/post violation clips |
| `data/users.json` | Users, roles, password hashes |
| `data/camera_policies.json` | Cameras, sources, detection zones |
| `data/locations.json` | Locations and zone templates |
| `models/best.pt` | YOLO weights |

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| Model not found | Ensure `models/best.pt` exists; run from `ppe_detection_system/` |
| Dashboard empty | Run detection first; refresh dashboard |
| Email not sent | Check `.env`; assign users in User Assignment; run `send_test_email.py` |
| Clips won't play | `python backend/scripts/reencode_violation_clips.py` |
| IP camera fails | Test URL in VLC/browser; detection uses `backend/detection/video_source.py` |
| OpenMP warning (Windows) | `set KMP_DUPLICATE_LIB_OK=TRUE` before running |
| Zone editor / RTSP preview | Click snapshot in Camera Setup → fullscreen editor fetches frame from server |

---

## Related docs

| File | Topic |
|------|-------|
| [TRAINING.md](ppe_detection_system/TRAINING.md) | Fine-tuning YOLO for your site |
| [.env.example](ppe_detection_system/.env.example) | Email and escalation settings |

---

## Production checklist

- [ ] Change default passwords in `data/users.json`
- [ ] Set `FLASK_SECRET_KEY` in `.env`
- [ ] Set `DASHBOARD_BASE_URL` for email escalation links
- [ ] Set `ALERT_ESCALATION_DELAY_SEC=7200` (2 hours) for production
- [ ] Train or download a PPE-capable YOLOv8 model
- [ ] Configure cameras and zones in Camera Setup
- [ ] Assign L1/L2/L3 users per camera in User Assignment
