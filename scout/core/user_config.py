from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from config import config_path


DEFAULT_CONFIG: dict[str, Any] = {
    "version": 1,
    "folders": [],
    "watch_interval_seconds": 20,
    "created_at": None,
    "updated_at": None,
}


def normalize_folder(path: str) -> str:
    return str(Path(path).expanduser().resolve())


def load_config() -> dict[str, Any]:
    path = config_path()
    if not path.exists():
        return DEFAULT_CONFIG.copy()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return DEFAULT_CONFIG.copy()
    merged = DEFAULT_CONFIG.copy()
    merged.update(data)
    merged["folders"] = [normalize_folder(folder) for folder in merged.get("folders", [])]
    return merged


def save_config(data: dict[str, Any]) -> dict[str, Any]:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    now = time.time()
    existing = load_config()
    payload = DEFAULT_CONFIG.copy()
    payload.update(data)
    payload["folders"] = sorted(dict.fromkeys(normalize_folder(folder) for folder in payload.get("folders", [])))
    payload["created_at"] = existing.get("created_at") or now
    payload["updated_at"] = now
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def set_folders(folders: list[str], watch_interval_seconds: int | None = None) -> dict[str, Any]:
    payload = load_config()
    payload["folders"] = folders
    if watch_interval_seconds is not None:
        payload["watch_interval_seconds"] = max(5, min(watch_interval_seconds, 3600))
    return save_config(payload)


def add_folders(folders: list[str]) -> dict[str, Any]:
    payload = load_config()
    payload["folders"] = [*payload.get("folders", []), *folders]
    return save_config(payload)


def configured_folders() -> list[str]:
    return [folder for folder in load_config().get("folders", []) if Path(folder).exists() and Path(folder).is_dir()]
