"""
PPE detection entry point.

Run: python app.py
"""
import sys

import backend._bootstrap  # noqa: F401

# Apply YOLO / PyTorch compatibility patches before any model load
import detection.model_loader  # noqa: F401

from detection.runner import main

if __name__ == "__main__":
    ok = main()
    sys.exit(0 if ok is not False else 1)
