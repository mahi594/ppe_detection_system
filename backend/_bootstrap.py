"""
Add backend/ to sys.path and set cwd to project root.

Import from entry points (server.py, app.py) and scripts before other backend imports.
"""
import os
import sys

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)

if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

try:
    if os.path.abspath(os.getcwd()) != PROJECT_ROOT:
        os.chdir(PROJECT_ROOT)
except OSError:
    pass
