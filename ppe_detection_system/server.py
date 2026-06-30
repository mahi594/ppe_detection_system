"""
FastAPI server entry point.

Run: python server.py
Then open http://127.0.0.1:5000
"""
import backend._bootstrap  # noqa: F401

from web.app import app, run_server

if __name__ == "__main__":
    run_server()
