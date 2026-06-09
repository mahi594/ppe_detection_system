"""
Shared filesystem paths for the PPE detection project.

All modules resolve data/, violations/, models/, .env, and frontend/ relative to PROJECT_ROOT
(the ppe_detection_system package folder), not relative to each submodule file.
"""
import os

# Root of the application (folder containing app.py, server.py, data/, etc.)
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
VIOLATIONS_DIR = os.path.join(PROJECT_ROOT, "violations")
MODELS_DIR = os.path.join(PROJECT_ROOT, "models")
MODEL_PATH = os.path.join(MODELS_DIR, "best.pt")
ENV_PATH = os.path.join(PROJECT_ROOT, ".env")

# HTML/CSS/JS dashboard UI (served by Flask routes in web/)
FRONTEND_DIR = os.path.join(PROJECT_ROOT, "frontend")
TEMPLATES_DIR = FRONTEND_DIR  # alias used by web routes
