#!/usr/bin/env python3
"""
RefAcademia — Spyder & Python / Anaconda Başlatıcısı

Spyder IDE içinde bu dosyayı açıp F5 (Run) tuşuna basmanız yeterlidir.
Uygulama arka planda çalışır (Spyder IPython konsolunu kilitlemez) ve
varsayılan tarayıcınızda http://127.0.0.1:8080 adresini otomatik açar.
"""

from __future__ import annotations

import json
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

# Proje klasörünü Python yoluna ekle (Spyder farklı çalışma dizinindeyse bile çalışır)
PROJECT_DIR = Path(__file__).resolve().parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))


def _is_running(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("app") in ("RefAcademia", "RefSuite")
    except Exception:
        return False


def _find_free_port(start: int = 8080, end: int = 8100) -> int:
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.2)
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return start


def start_refacademia(open_browser: bool = True, port: int | None = None) -> str:
    """RefAcademia sunucusunu arka plan iş parçacığında başlatır ve URL döndürür."""
    for p in range(8080, 8091):
        if _is_running(p):
            url = f"http://127.0.0.1:{p}/"
            print(f"[RefAcademia] Zaten çalışıyor: {url}")
            if open_browser:
                webbrowser.open(url)
            return url

    chosen_port = port or _find_free_port(8080, 8100)
    url = f"http://127.0.0.1:{chosen_port}/"

    import uvicorn
    from app import app as fastapi_app

    config = uvicorn.Config(fastapi_app, host="127.0.0.1", port=chosen_port, log_level="warning")
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.time() + 12.0
    while time.time() < deadline:
        if _is_running(chosen_port):
            break
        time.sleep(0.25)

    print(f"[RefAcademia] Hazır ve çalışıyor: {url}")
    if open_browser:
        webbrowser.open(url)
    return url


if __name__ == "__main__":
    is_interactive = hasattr(sys, "ps1") or "SPYDER_ARGS" in __import__("os").environ or "ipykernel" in sys.modules
    url = start_refacademia(open_browser=True)
    if not is_interactive:
        print("Kapatmak için Ctrl+C tuşlarına basın...")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n[RefAcademia] Kapatıldı.")
