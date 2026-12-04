"""Archival Retrieval System — desktop launcher.

Run:  python app.py            (opens the desktop window)
      python app.py --browser  (opens in your web browser instead)
"""
from __future__ import annotations

import argparse
import logging
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from archive.config import load_settings  # noqa: E402
from archive.server import create_app  # noqa: E402


def free_port(preferred: int) -> int:
    for port in [preferred] + list(range(preferred + 1, preferred + 50)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return preferred


def main():
    ap = argparse.ArgumentParser(description="Archival Retrieval System")
    ap.add_argument("--browser", action="store_true", help="open in the default web browser instead of a window")
    ap.add_argument("--no-ui", action="store_true", help="only run the server (for testing)")
    args = ap.parse_args()

    cfg = load_settings()
    port = free_port(int(cfg["port"]))
    app, svc = create_app(cfg)
    logging.getLogger("werkzeug").setLevel(logging.WARNING)

    threading.Thread(target=lambda: app.run(host="127.0.0.1", port=port, threaded=True, use_reloader=False),
                     daemon=True).start()
    svc.rebuild_async()
    svc.watch()
    url = f"http://127.0.0.1:{port}/"
    print(f"[archive] data folder: {cfg['data_dir']}")
    print(f"[archive] UI at {url}")
    time.sleep(0.6)

    if args.no_ui:
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            return

    if not args.browser:
        try:
            import webview  # pywebview: native desktop window
            webview.create_window("Archival Retrieval System", url, width=1440, height=900, min_size=(1000, 640))
            webview.start()
            return
        except Exception as exc:
            print(f"[archive] desktop window unavailable ({exc}); opening browser instead")

    webbrowser.open(url)
    print("[archive] Close this window (or press Ctrl+C) to quit.")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
