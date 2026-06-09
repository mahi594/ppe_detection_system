"""
Flask server entry point (backward-compatible shim).

Full implementation: web/app.py and web/routes/
Run: python server.py
Then open http://127.0.0.1:5000
"""
from web.app import app, run_server

if __name__ == "__main__":
    run_server()
