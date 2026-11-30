#!/usr/bin/env python3
"""RefAcademia cross-platform launcher (macOS, Windows, Linux) — starts server and opens browser."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
LOG_FILE = APP_DIR / "refacademia.log"


def is_refsuite_running(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("app") in ("RefAcademia", "RefSuite")
    except Exception:
        return False


def is_port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) != 0


def open_url(url: str) -> None:
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", url])
        elif sys.platform.startswith("linux"):
            subprocess.Popen(["xdg-open", url])
        else:
            webbrowser.open(url)
    except Exception:
        webbrowser.open(url)


def show_alert(msg: str) -> None:
    print(msg, file=sys.stderr)
    if sys.platform == "darwin":
        try:
            safe = msg.replace('"', '\\"')
            subprocess.run(
                ["osascript", "-e", f'display dialog "{safe}" with title "RefAcademia" buttons {{"Tamam"}} default button 1'],
                check=False,
            )
        except Exception:
            pass


def main() -> None:
    # 1. Check if RefAcademia is already running on 8080-8090
    for port in range(8080, 8091):
        if is_refsuite_running(port):
            open_url(f"http://127.0.0.1:{port}/")
            return

    # 2. Pick a free port starting at 8080
    chosen_port = None
    for port in range(8080, 8101):
        if is_port_free(port):
            chosen_port = port
            break

    if chosen_port is None:
        show_alert("Uygun bir yerel port (8080-8100) bulunamadı.")
        sys.exit(1)

    # 3. Start uvicorn in background (cross-platform: macOS / Linux / Windows)
    log_fp = open(LOG_FILE, "a", encoding="utf-8")
    popen_kwargs = {
        "stdout": log_fp,
        "stderr": log_fp,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        popen_kwargs["start_new_session"] = True

    subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app:app",
            "--app-dir",
            str(APP_DIR),
            "--host",
            "0.0.0.0",
            "--port",
            str(chosen_port),
        ],
        **popen_kwargs,
    )

    # 4. Wait until server is ready, then open browser
    deadline = time.time() + 10.0
    while time.time() < deadline:
        if is_refsuite_running(chosen_port):
            open_url(f"http://127.0.0.1:{chosen_port}/")
            return
        time.sleep(0.25)

    show_alert(f"RefAcademia başlatılamadı. Ayrıntılar için {LOG_FILE} dosyasına bakın.")
    sys.exit(1)


if __name__ == "__main__":
    main()
