# Frontend

Dashboard UI pages (HTML, CSS, and JavaScript).

Flask serves these files from `web/routes/` using `paths.FRONTEND_DIR`.

| File | Route |
|------|-------|
| `login.html` | `/login` |
| `ppe.html` | `/dashboard-v2` (main dashboard) |
| `dashboard.html` | `/dashboard` (legacy) |
| `camera_setup.html` | `/camera-setup` |
| `location_setup.html` | `/location-setup` |

Edit these files to change the look and behavior of the dashboard. API calls go to `/api/...` on the same server (`python server.py`).
