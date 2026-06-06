from __future__ import annotations

import os
from pathlib import Path


DEFAULT_HOST = os.getenv("SCOUT_HOST", "127.0.0.1")
DEFAULT_PORT = int(os.getenv("SCOUT_PORT", "7823"))

TEXT_EXTENSIONS = {
    ".bat",
    ".cfg",
    ".conf",
    ".csv",
    ".css",
    ".env",
    ".go",
    ".html",
    ".ini",
    ".java",
    ".js",
    ".json",
    ".jsx",
    ".log",
    ".md",
    ".py",
    ".rs",
    ".sh",
    ".sql",
    ".ts",
    ".tsx",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tiff", ".svg"}

SKIP_DIRS = {
    ".cache",
    ".git",
    ".hg",
    ".mypy_cache",
    ".next",
    ".pytest_cache",
    ".ruff_cache",
    ".svn",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "target",
    "venv",
}

PRIVATE_FILE_NAMES = {
    ".env",
    ".env.local",
    ".env.development",
    ".env.production",
    ".env.test",
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
}

PRIVATE_EXTENSIONS = {".key", ".pem", ".p12", ".pfx", ".crt", ".cer"}

PRIVATE_NAME_PARTS = {
    "secret",
    "secrets",
    "credential",
    "credentials",
    "private",
    "token",
}

MAX_TEXT_BYTES = 64_000
MAX_INDEXABLE_FILE_BYTES = int(os.getenv("SCOUT_MAX_FILE_BYTES", str(10 * 1024 * 1024)))
DEFAULT_LIMIT = 10


def data_dir() -> Path:
    configured = os.getenv("SCOUT_HOME")
    if configured:
        return Path(configured).expanduser()
    return Path.home() / ".scout"


def db_path() -> Path:
    configured = os.getenv("SCOUT_DB_PATH")
    if configured:
        return Path(configured).expanduser()
    return data_dir() / "scout.db"


def config_path() -> Path:
    configured = os.getenv("SCOUT_CONFIG_PATH")
    if configured:
        return Path(configured).expanduser()
    return data_dir() / "config.json"
