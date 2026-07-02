from __future__ import annotations

import platform
import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from config import DEFAULT_HOST, DEFAULT_PORT, config_path, db_path
from explorer import clean_index, index_stats, preview_file, recent_files, reset_index, security_audit, workspace_suggestions
from history import clear_history, search_history
from indexer import index_path
from search import search_files
from storage import session
from user_config import add_folders, configured_folders, load_config, set_folders


app = FastAPI(
    title="Scout Core",
    description="Local-first file indexing and search API.",
    version="0.1.0",
)


class IndexRequest(BaseModel):
    path: str = Field(..., min_length=1)
    include_private: bool = False
    max_file_bytes: int = Field(default=10 * 1024 * 1024, ge=1)


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    limit: int = Field(default=10, ge=1, le=50)
    extension: str | None = None


class PreviewRequest(BaseModel):
    path: str = Field(..., min_length=1)
    query: str | None = None
    lines: int = Field(default=16, ge=3, le=80)


class ConfigRequest(BaseModel):
    folders: list[str] = Field(default_factory=list)
    watch_interval_seconds: int | None = Field(default=None, ge=5, le=3600)
    append: bool = False


class SecurityRequest(BaseModel):
    path: str | None = None


@app.get("/health")
def health() -> dict:
    return {
        "ok": True,
        "service": "scout-core",
        "version": "0.1.0",
        "capabilities": ["search", "stats", "preview", "config", "watch"],
    }


@app.get("/status")
def status() -> dict:
    with session() as connection:
        row = connection.execute(
            """
            SELECT
                COUNT(*) AS files,
                COALESCE(SUM(size), 0) AS bytes,
                MAX(indexed_at) AS last_indexed_at
            FROM files
            """
        ).fetchone()
    return {
        "files": row["files"],
        "bytes": row["bytes"],
        "last_indexed_at": row["last_indexed_at"],
        "db_path": str(db_path()),
        "config": load_config(),
    }


@app.get("/config")
def get_config() -> dict:
    return load_config()


@app.post("/config")
def update_config(request: ConfigRequest) -> dict:
    try:
        if request.append:
            return add_folders(request.folders)
        return set_folders(request.folders, request.watch_interval_seconds)
    except OSError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/index-configured")
def index_configured() -> dict:
    folders = configured_folders()
    results = []
    scanned = indexed = skipped = failed = removed = 0
    for folder in folders:
        result = index_path(folder)
        results.append(result)
        scanned += result["scanned"]
        indexed += result["indexed"]
        skipped += result["skipped"]
        failed += result["failed"]
        removed += result["removed"]
    return {
        "folders": folders,
        "results": results,
        "scanned": scanned,
        "indexed": indexed,
        "skipped": skipped,
        "failed": failed,
        "removed": removed,
        "total_folders": len(folders),
    }


@app.get("/stats")
def stats() -> dict:
    return index_stats()


@app.get("/recent")
def recent(limit: int = 10, extension: str | None = None) -> dict:
    return recent_files(limit, extension)


@app.get("/suggest")
def suggest() -> dict:
    return workspace_suggestions()


@app.get("/history")
def history(limit: int = 20) -> dict:
    return search_history(limit)


@app.post("/history/clear")
def history_clear() -> dict:
    return clear_history()


@app.post("/security")
def security(request: SecurityRequest) -> dict:
    return security_audit(request.path)


@app.post("/preview")
def preview(request: PreviewRequest) -> dict:
    try:
        return preview_file(request.path, request.query, request.lines)
    except (FileNotFoundError, IsADirectoryError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/clean")
def clean() -> dict:
    return clean_index()


@app.post("/reset")
def reset() -> dict:
    return reset_index()


@app.get("/doctor")
def doctor() -> dict:
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "database": str(db_path()),
        "config_path": str(config_path()),
        "database_parent_exists": db_path().parent.exists(),
        "cwd": str(Path.cwd()),
    }


@app.post("/index")
def index(request: IndexRequest) -> dict:
    try:
        return index_path(
            request.path,
            include_private=request.include_private,
            max_file_bytes=request.max_file_bytes,
        )
    except (FileNotFoundError, NotADirectoryError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/search")
def search(request: SearchRequest) -> dict:
    return search_files(request.query, request.limit, request.extension)


def main() -> None:
    uvicorn.run(app, host=DEFAULT_HOST, port=DEFAULT_PORT, log_level="warning")


if __name__ == "__main__":
    main()
