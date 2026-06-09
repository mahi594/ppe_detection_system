# PPE Detection System

Real-time **Personal Protective Equipment (PPE) monitoring** for construction and industrial sites. The system uses **YOLOv8** to detect missing helmets, vests, masks, and glasses from webcam, IP camera, or recorded video feeds. Violations are saved with snapshots and clips, reviewed on a **Flask web dashboard**, and optionally sent by **email**.

## Quick start

```bash
cd ppe_detection_system
pip install -r requirements.txt
```

1. Place your model at `models/best.pt` (or run `python scripts/download_model.py`).
2. Edit video source and thresholds in `config/settings.py`.
3. Run detection: `python app.py`
4. Run dashboard (separate terminal): `python server.py` → open http://127.0.0.1:5000

Default login: `admin` / `admin` (change in production via `data/users.json`).

## Documentation

Full documentation lives in **[ppe_detection_system/README.md](ppe_detection_system/README.md)**:

- Tech stack and dependencies
- Folder and file architecture
- How detection, dashboard, and services fit together
- Configuration, environment variables, and scripts
- Data storage and default users

Additional guides:

- **[TRAINING.md](ppe_detection_system/TRAINING.md)** — fine-tuning the YOLO model
- **[.env.example](ppe_detection_system/.env.example)** — email alert configuration

## Repository layout

```
ppe_detection_system/          ← application root (run all commands from here)
├── app.py                     ← detection entry point
├── server.py                  ← dashboard entry point
├── config/                    ← settings and thresholds
├── detection/                 ← YOLO pipeline (core CV logic)
├── services/                  ← DB, cameras, users, email
├── frontend/                  ← HTML dashboard UI
├── web/                       ← Flask server + API routes (no HTML here)
├── scripts/                   ← utilities (multi-camera, training, clips)
├── data/                      ← JSON config (users, cameras, locations)
├── violations/                ← saved snapshots, clips, SQLite DB
└── models/                    ← best.pt (YOLO weights)
```

## Typical workflow

| Step | Command | Purpose |
|------|---------|---------|
| 1 | `python server.py` | Start dashboard |
| 2 | `python scripts/run_demo_cameras.py` | Run detection on all configured cameras |
| 3 | Browser → `/dashboard-v2` | Review violations, KPIs, camera detail |
| 4 | `/camera-setup`, `/location-setup` | Admin: configure cameras and zones |

## License & notes

Train or download a PPE-capable YOLOv8 model before deployment. For production, change default passwords, set `FLASK_SECRET_KEY`, and configure SMTP in `.env` for email alerts.
