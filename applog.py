"""Structured application logging with size-based rotation.

Writes JSON lines to ./data/logs/app.log (override with OBF_LOG_DIR). The log
rotates when it exceeds OBF_LOG_MAX_MB (default 5) and keeps
OBF_LOG_KEEP (default 3) rotated files. Each record carries UTC and local
timestamps, a level, and a module name. Thread-safe.
"""
import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = Path(os.environ.get("OBF_LOG_DIR", BASE_DIR / "data" / "logs"))
MAX_BYTES = int(os.environ.get("OBF_LOG_MAX_MB", "5")) * 1024 * 1024
KEEP = max(1, int(os.environ.get("OBF_LOG_KEEP", "3")))
APP_FILE = "app.log"

_lock = threading.Lock()


def _ensure_dir():
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass


def _rotate_if_needed():
    path = LOG_DIR / APP_FILE
    try:
        if path.exists() and path.stat().st_size > MAX_BYTES:
            for k in range(KEEP - 1, 0, -1):
                older = LOG_DIR / f"{APP_FILE}.{k}"
                newer = LOG_DIR / f"{APP_FILE}.{k + 1}"
                if older.exists():
                    older.replace(newer)
            path.replace(LOG_DIR / f"{APP_FILE}.1")
    except OSError:
        pass


def log(level, module, message, **fields):
    """Append one structured record. Never raises."""
    record = {
        "ts_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "ts_local": datetime.now().astimezone().isoformat(timespec="seconds"),
        "level": level,
        "module": module,
        "message": message,
    }
    if fields:
        record["fields"] = fields
    try:
        with _lock:
            _ensure_dir()
            _rotate_if_needed()
            with open(LOG_DIR / APP_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


def debug(module, message, **fields):
    log("debug", module, message, **fields)


def info(module, message, **fields):
    log("info", module, message, **fields)


def warning(module, message, **fields):
    log("warn", module, message, **fields)


def error(module, message, **fields):
    log("error", module, message, **fields)
