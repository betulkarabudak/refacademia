#!/usr/bin/env python3
"""
RefAcademia Cross-Platform Standalone Entry Point (Windows .exe, macOS .app, Linux binary).
Starts the FastAPI/Uvicorn server on port 8080 (or next free port) and opens the browser.
"""

from __future__ import annotations

import json
import socket
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from app import app as fastapi_app


def _is_refsuite_running(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("app") in ("RefAcademia", "RefSuite")
    except Exception:
        return False


def _is_port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) != 0


def _open_browser_when_ready(port: int) -> None:
    url = f"http://127.0.0.1:{port}/"
    deadline = time.time() + 12.0
    while time.time() < deadline:
        if _is_refsuite_running(port):
            webbrowser.open(url)
            return
        time.sleep(0.25)
    webbrowser.open(url)


def main() -> None:
    # 1. If already running on 8080-8090, just open browser and exit
    for port in range(8080, 8091):
        if _is_refsuite_running(port):
            webbrowser.open(f"http://127.0.0.1:{port}/")
            return

    # 2. Pick free port starting at 8080
    chosen_port = 8080
    for port in range(8080, 8101):
        if _is_port_free(port):
            chosen_port = port
            break

    # 3. Open browser in background thread once Uvicorn is listening
    threading.Thread(target=_open_browser_when_ready, args=(chosen_port,), daemon=True).start()

    # 4. Run Uvicorn directly in-process (log_config=None avoids --noconsole stdout=None crash on Windows)
    uvicorn.run(fastapi_app, host="127.0.0.1", port=chosen_port, log_config=None)


if __name__ == "__main__":
    main()
