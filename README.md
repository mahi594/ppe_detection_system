# PPE Detection System

Real-time PPE monitoring for construction, manufacturing, and industrial workplaces. This project uses computer vision and a web-based dashboard to detect missing personal protective equipment such as helmets, vests, masks, and glasses, record violations, and notify responsible users.

This README is written as a handover guide so that a new maintainer or operator can understand the system quickly and run it without guesswork.

For a deeper technical and academic document, see [DOCUMENTATION.md](DOCUMENTATION.md).

Project screenshots and visual evidence can be stored in the [images_project](images_project) folder and referenced from the documentation when needed.

---

## 1. What this project does

The system monitors video input from one or more cameras and detects whether workers are wearing required safety gear. When a violation is detected, it can:

- save evidence in the form of snapshots and clips,
- store violation records in the system database,
- show the information on a dashboard,
- send escalation emails to assigned users.

In short, this project helps organizations improve workplace safety by automating PPE compliance monitoring.

---

## 2. Who should use this system

This project is intended for:

- system administrators who monitor compliance and configure the platform,
- users assigned by the system administrator for operational access,
- developers who need to maintain or extend the platform.

---

## 3. Quick start

Run all commands from the project root folder:

```bash
cd ppe_detection_system
pip install -r requirements.txt
python backend/scripts/download_model.py
```

### Start the dashboard

Open one terminal and run:

```bash
python server.py
```

Then open:

- http://127.0.0.1:5000

Default login credentials:

- username: admin
- password: admin

Change these before using the system in production.

### Start detection

Open a second terminal and run:

```bash
python backend/scripts/run_demo_cameras.py
```

You may also run the single-camera entry point:

```bash
python app.py
```

---

## 4. System overview

The project has three main parts:

1. Detection engine
   - reads video frames,
   - detects persons and PPE items,
   - decides whether a violation should be recorded.

2. Backend services
   - stores violation data,
   - manages users, cameras, locations, and policies,
   - handles email escalations.

3. Web dashboard
   - provides one unified monitoring interface,
   - displays violations and system status,
   - provides admin pages for setup and configuration.

---

## 5. Tech stack

| Layer | Technology |
|---|---|
| Backend | Python, FastAPI |
| AI / Vision | YOLOv8, PyTorch, OpenCV, NumPy |
| Frontend | HTML, CSS, JavaScript |
| Storage | JSON files and SQLite/PostgreSQL support |
| Media processing | FFmpeg via imageio-ffmpeg |
| Alerts | SMTP email notifications |

---

## 6. Project structure

```text
ppe_detection_system/
├── app.py
├── server.py
├── requirements.txt
├── README.md
├── DOCUMENTATION.md
├── TRAINING.md
├── backend/
│   ├── config/
│   │   └── settings.py
│   ├── detection/
│   │   ├── runner.py
│   │   ├── model_loader.py
│   │   └── ...
│   ├── services/
│   │   ├── users.py
│   │   ├── email_alert.py
│   │   └── ...
│   ├── web/
│   │   └── routes/
│   └── scripts/
├── frontend/
│   ├── pages/
│   └── static/js/common.js
├── data/
├── models/
├── output_frames/
├── training/
└── violations/
```

### Important folders and files

| Path | Purpose |
|---|---|
| app.py | Launches single-source detection |
| server.py | Starts the web dashboard |
| backend/detection/ | Core detection pipeline |
| backend/services/ | Rules, alerts, cameras, users, and violation handling |
| backend/web/routes/ | API and page routing |
| frontend/pages/ | HTML pages for login, dashboard, camera setup, and user management |
| frontend/static/js/common.js | Shared dashboard UI and sidebar logic |
| backend/config/settings.py | Detection thresholds and configuration |
| data/ | JSON-based configuration data |
| violations/ | Stored violation evidence and database files |
| models/ | YOLO model weights such as best.pt |

---

## 7. How the system works

### Detection flow

1. A camera source provides video input.
2. The detection engine analyzes each frame.
3. PPE items are identified and compared with safety rules.
4. If a violation is confirmed, evidence is stored.
5. The dashboard and alert system are updated.

### Dashboard flow

1. Open the dashboard in the browser.
2. Review violations and system status.
3. Configure locations, cameras, and users from the admin pages.
4. Assign alert recipients for escalation.

---

## 8. Model source and setup

The detection system relies on a trained YOLO model for PPE recognition. The model file is expected to be stored in the models folder as best.pt.

### Where the model comes from

The project is designed to use a YOLOv8-based weights file. The model is sourced from the Construction-PPE-Detection repository:

- https://github.com/Ansarimajid/Construction-PPE-Detection
- Model file used: Model/ppe.pt

The repository also includes a fallback download option from Hugging Face:

- https://huggingface.co/Hansung-Cho/yolov8-ppe-detection

In this repository, the recommended way to obtain it is by running:

```bash
python backend/scripts/download_model.py
```

This script helps download or prepare the model into the expected location so the detection pipeline can load it correctly.

### Important note

If the model file is missing, the system will not be able to run detection properly. The expected file path is:

- models/best.pt

If you already have a trained model, you can place it there manually instead of downloading it.

### Why this is important

The model is the core intelligence behind the system. Without it, the application can start the dashboard but cannot perform PPE detection effectively.

### Updating violation policies during runtime

If you change a violation rule or policy from the camera setup page and save it, the running detection process can pick up the updated configuration automatically. The new rule will be applied to later frames and future detections without needing a full restart of the system.

Note that this applies to policy changes during live monitoring. Existing stored violations are not retroactively changed.

---

## 9. Configuration

### Environment variables

Create a local environment file if email support is needed:

```bash
copy .env.example .env
```

Important settings include:

- SENDER_EMAIL
- EMAIL_PASSWORD
- DASHBOARD_BASE_URL
- ALERT_ESCALATION_DELAY_SEC

### Main configuration file

Edit [backend/config/settings.py](backend/config/settings.py) to adjust:

- video source,
- detection sensitivity,
- confirmation rules,
- clip length,
- alert timing.

### Default users

On first run, the system may use a default system administrator account such as:

| Username | Password | Role |
|---|---|---|
| admin | admin | system admin |

Additional users are created and assigned by the system administrator as needed. Change the default password before production use.

---

## 10. How to use the dashboard

The project has one main dashboard interface, which is served at:

- /dashboard

The older /dashboard-v2 path is only a legacy redirect to the same dashboard.

### Sidebar navigation

The sidebar provides access to:

- Dashboard: main monitoring screen
- Location & Zone Setup: configure locations and restricted zones
- Camera Setup: add and manage camera sources
- User Assignment: assign users and alert contacts
- Violation Lookup: search past violations
- All Cameras: overview across multiple cameras

---

## 11. Common maintenance tasks

### Install dependencies

```bash
pip install -r requirements.txt
```

### Download the model

```bash
python backend/scripts/download_model.py
```

### Test email sending

```bash
python backend/scripts/send_test_email.py
```

### Re-encode violation clips if playback fails

```bash
python backend/scripts/reencode_violation_clips.py
```

### Train or improve the model

See [TRAINING.md](TRAINING.md) for training guidance.

---

## 12. Data and storage locations

| Location | What it contains |
|---|---|
| data/ | JSON configuration such as users, locations, and camera policies |
| violations/ | violation metadata, snapshots, and clips |
| models/ | trained detection weights |

Make sure these folders are preserved during deployment or migration.

---

## 13. Troubleshooting

| Problem | Suggested fix |
|---|---|
| Model not found | Ensure models/best.pt exists |
| Dashboard shows nothing | Start the detection process and refresh the page |
| Email alerts are not sent | Check .env values and assigned users |
| Clip files do not play | Re-encode them with the script above |
| Camera feed fails | Check the camera URL or source configuration |
| Windows OpenMP warning | Run with KMP_DUPLICATE_LIB_OK=TRUE |

---

## 14. Production checklist

- [ ] Change default passwords
- [ ] Configure email settings
- [ ] Set dashboard URL for escalation links
- [ ] Add or verify the model file
- [ ] Configure cameras and zones
- [ ] Assign users to locations and alert levels
