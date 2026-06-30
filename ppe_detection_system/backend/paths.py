"""
Shared filesystem paths for the PPE detection project.

PROJECT_ROOT is the folder containing server.py, data/, models/, frontend/, and backend/.
"""
import os

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
VIOLATIONS_DIR = os.path.join(PROJECT_ROOT, "violations")
MODELS_DIR = os.path.join(PROJECT_ROOT, "models")
MODEL_PATH = os.path.join(MODELS_DIR, "best.pt")
ENV_PATH = os.path.join(PROJECT_ROOT, ".env")

FRONTEND_DIR = os.path.join(PROJECT_ROOT, "frontend")
FRONTEND_PAGES_DIR = os.path.join(FRONTEND_DIR, "pages")
FRONTEND_STATIC_DIR = os.path.join(FRONTEND_DIR, "static")

# Backward-compatible alias used by web routes
TEMPLATES_DIR = FRONTEND_PAGES_DIR
