from __future__ import annotations

import os
import time
from pathlib import Path

from config import MAX_TEXT_BYTES
from indexer import is_private_file
from search import normalize_extension
from storage import session
from user_config import configured_folders


def format_reason(row, terms: list[str]) -> str:
    name = row["name"].lower()
    parent = row["parent"].lower()
    snippet = row["snippet"].lower()
    reasons = []
    if any(term in name for term in terms):
        reasons.append("filename")
    if any(term in parent for term in terms):
        reasons.append("path")
    if any(term in snippet for term in terms):
        reasons.append("content")
    if not reasons:
        reasons.append("metadata")
    return ", ".join(reasons)


def recent_files(limit: int = 10, extension: str | None = None) -> dict:
    limit = max(1, min(limit, 50))
    extension = normalize_extension(extension)
    params: list[object] = []
    sql = "SELECT * FROM files"
    if extension:
        sql += " WHERE extension = ?"
        params.append(extension)
    sql += " ORDER BY modified_at DESC LIMIT ?"
    params.append(limit)

    with session() as connection:
        rows = connection.execute(sql, params).fetchall()

    return {
        "count": len(rows),
        "results": [
            {
                "path": row["path"],
                "name": row["name"],
                "extension": row["extension"],
                "size": row["size"],
                "modified_at": row["modified_at"],
                "snippet": row["snippet"][:200],
                "exists": Path(row["path"]).exists(),
            }
            for row in rows
        ],
    }


def index_stats() -> dict:
    with session() as connection:
        summary = connection.execute(
            """
            SELECT
                COUNT(*) AS files,
                COALESCE(SUM(size), 0) AS bytes,
                MAX(indexed_at) AS last_indexed_at,
                COUNT(DISTINCT parent) AS folders
            FROM files
            """
        ).fetchone()
        extensions = connection.execute(
            """
            SELECT COALESCE(NULLIF(extension, ''), '[none]') AS extension, COUNT(*) AS count, COALESCE(SUM(size), 0) AS bytes
            FROM files
            GROUP BY extension
            ORDER BY count DESC, bytes DESC
            LIMIT 12
            """
        ).fetchall()
        largest = connection.execute(
            """
            SELECT path, name, extension, size, modified_at
            FROM files
            ORDER BY size DESC
            LIMIT 8
            """
        ).fetchall()
        folders = connection.execute(
            """
            SELECT parent, COUNT(*) AS count
            FROM files
            GROUP BY parent
            ORDER BY count DESC
            LIMIT 8
            """
        ).fetchall()

    return {
        "summary": dict(summary),
        "extensions": [dict(row) for row in extensions],
        "largest": [dict(row) for row in largest],
        "folders": [dict(row) for row in folders],
    }


def clean_index() -> dict:
    with session() as connection:
        rows = connection.execute("SELECT path FROM files").fetchall()
        removed = 0
        for row in rows:
            if not Path(row["path"]).exists():
                connection.execute("DELETE FROM files WHERE path = ?", (row["path"],))
                removed += 1
        total = connection.execute("SELECT COUNT(*) AS count FROM files").fetchone()["count"]
    return {"removed": removed, "total": total}


def reset_index() -> dict:
    with session() as connection:
        before = connection.execute("SELECT COUNT(*) AS count FROM files").fetchone()["count"]
        connection.execute("DELETE FROM files")
        connection.execute("INSERT INTO files_fts(files_fts) VALUES ('rebuild')")
    return {"removed": before, "total": 0}


def preview_file(path: str, query: str | None = None, lines: int = 12) -> dict:
    target = Path(path).expanduser().resolve()
    if not target.exists():
        raise FileNotFoundError(f"Path does not exist: {target}")
    if not target.is_file():
        raise IsADirectoryError(f"Path is not a file: {target}")

    lines = max(3, min(lines, 80))
    raw = target.read_bytes()[:MAX_TEXT_BYTES]
    text = raw.decode("utf-8", errors="ignore")
    split = text.splitlines()
    query_terms = [part.lower() for part in (query or "").split() if len(part) > 1]
    start = 0
    if query_terms:
        for index, line in enumerate(split):
            lowered = line.lower()
            if any(term in lowered for term in query_terms):
                start = max(0, index - 3)
                break
    selected = split[start : start + lines]
    return {
        "path": str(target),
        "name": target.name,
        "size": target.stat().st_size,
        "modified_at": target.stat().st_mtime,
        "line_start": start + 1,
        "line_end": start + len(selected),
        "truncated": len(raw) >= MAX_TEXT_BYTES or start + lines < len(split),
        "lines": [{"number": start + offset + 1, "text": line} for offset, line in enumerate(selected)],
    }


def workspace_suggestions() -> dict:
    with session() as connection:
        rows = connection.execute(
            """
            SELECT name, extension, parent, modified_at
            FROM files
            ORDER BY modified_at DESC
            LIMIT 25
            """
        ).fetchall()
    extensions = sorted({row["extension"] for row in rows if row["extension"]})
    names = [Path(row["name"]).stem.replace("_", " ").replace("-", " ") for row in rows[:8]]
    suggestions = []
    for name in names:
        if name and name.lower() not in suggestions:
            suggestions.append(name.lower())
    suggestions.extend([f"{extension} files" for extension in extensions[:6]])
    suggestions.extend(["files edited this week", "largest files", "recent markdown notes"])
    return {"suggestions": suggestions[:12], "generated_at": time.time()}


def security_audit(path: str | None = None) -> dict:
    roots = [Path(path).expanduser().resolve()] if path else [Path(folder) for folder in configured_folders()]
    private_candidates = []
    for root in roots:
        if not root.exists() or not root.is_dir():
            continue
        for current_root, _, filenames in os.walk(root):
            for filename in filenames:
                candidate = Path(current_root) / filename
                if is_private_file(candidate):
                    private_candidates.append(str(candidate))
                    if len(private_candidates) >= 50:
                        break
            if len(private_candidates) >= 50:
                break

    with session() as connection:
        indexed_private = connection.execute(
            """
            SELECT path
            FROM files
            WHERE lower(name) IN ('.env', '.env.local', '.env.production', '.env.development', '.env.test')
               OR lower(name) LIKE '%secret%'
               OR lower(name) LIKE '%token%'
               OR lower(name) LIKE '%credential%'
               OR lower(name) LIKE '%private%'
               OR lower(extension) IN ('.pem', '.key', '.p12', '.pfx')
            LIMIT 50
            """
        ).fetchall()

    return {
        "private_candidates_found": len(private_candidates),
        "private_candidates_sample": private_candidates[:10],
        "indexed_private_count": len(indexed_private),
        "indexed_private_sample": [row["path"] for row in indexed_private],
        "safe": len(indexed_private) == 0,
    }
