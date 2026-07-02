from __future__ import annotations

import re
import time
from datetime import datetime, timedelta
from pathlib import Path

from config import DEFAULT_LIMIT, IMAGE_EXTENSIONS
from history import record_search
from storage import session


STOP_WORDS = {
    "a",
    "all",
    "and",
    "any",
    "for",
    "from",
    "i",
    "me",
    "my",
    "of",
    "show",
    "that",
    "the",
    "to",
}


def normalize_extension(extension: str | None) -> str | None:
    if not extension:
        return None
    extension = extension.strip().lower()
    return extension if extension.startswith(".") else f".{extension}"


def query_intent(query: str, extension: str | None = None) -> dict:
    lowered = query.lower()
    inferred_extensions: list[str] = []
    kind: str | None = None
    sort = "relevance"
    min_size: int | None = None

    if extension:
        inferred_extensions.append(normalize_extension(extension) or extension)

    if "react component" in lowered or "react components" in lowered:
        inferred_extensions.extend([".tsx", ".jsx"])
        kind = "react components"

    if "typescript" in lowered or "ts files" in lowered:
        inferred_extensions.extend([".ts", ".tsx"])

    if "python" in lowered or "py files" in lowered:
        inferred_extensions.append(".py")

    if "markdown" in lowered or "notes" in lowered:
        inferred_extensions.extend([".md", ".txt"])

    if "screenshot" in lowered or "screenshots" in lowered or "images" in lowered:
        inferred_extensions.extend(sorted(IMAGE_EXTENSIONS))
        kind = "screenshots/images"

    if "env file" in lowered or "env files" in lowered or "environment file" in lowered:
        kind = "environment files"

    if "large file" in lowered or "large files" in lowered or "big file" in lowered or "big files" in lowered:
        sort = "size"
        kind = kind or "large files"

    if "recent" in lowered or "latest" in lowered or "newest" in lowered:
        sort = "modified"

    if "oldest" in lowered:
        sort = "oldest"

    unique_extensions = sorted(dict.fromkeys(ext for ext in inferred_extensions if ext))
    return {"extensions": unique_extensions, "sort": sort, "min_size": min_size, "kind": kind}


def time_window(query: str) -> tuple[float | None, str | None]:
    now = datetime.now()
    lowered = query.lower()
    if "today" in lowered:
        start = datetime(now.year, now.month, now.day)
        return start.timestamp(), "today"
    if "yesterday" in lowered:
        start = datetime(now.year, now.month, now.day) - timedelta(days=1)
        return start.timestamp(), "yesterday"
    if "this week" in lowered or "edited this week" in lowered:
        start = now - timedelta(days=7)
        return start.timestamp(), "this week"
    if "last week" in lowered:
        start = now - timedelta(days=14)
        return start.timestamp(), "last week"
    if "last month" in lowered or "this month" in lowered:
        start = now - timedelta(days=31)
        return start.timestamp(), "last month"
    return None, None


def query_terms(query: str) -> list[str]:
    words = re.findall(r"[A-Za-z0-9_.-]+", query.lower())
    cleaned: list[str] = []
    for word in words:
        if word in STOP_WORDS or len(word) < 2:
            continue
        if word in {
            "big",
            "component",
            "components",
            "edited",
            "file",
            "files",
            "find",
            "large",
            "last",
            "latest",
            "newest",
            "oldest",
            "recent",
            "screenshot",
            "screenshots",
            "show",
            "this",
            "week",
            "month",
            "working",
            "worked",
        }:
            continue
        cleaned.append(word)
    return cleaned


def fts_query(terms: list[str]) -> str:
    if not terms:
        return "*"
    return " OR ".join(f'"{term}"' for term in terms)


def score_details(row, terms: list[str]) -> dict:
    haystack = f"{row['name']} {row['parent']} {row['extension']} {row['snippet']}".lower()
    hits = sum(1 for term in terms if term in haystack)
    name_hits = sum(1 for term in terms if term in row["name"].lower())
    path_hits = sum(1 for term in terms if term in row["parent"].lower())
    content_hits = sum(1 for term in terms if term in row["snippet"].lower())
    freshness = max(0.0, 1.0 - ((time.time() - row["modified_at"]) / (86400 * 365)))
    lexical = 0.25 if not terms else hits / len(terms)
    size_signal = min(row["size"] / (1024 * 1024), 1.0) * 0.04
    score = (lexical * 0.48) + (name_hits * 0.22) + (content_hits * 0.10) + (path_hits * 0.08) + (freshness * 0.08) + size_signal
    return {
        "score": round(min(score, 1.0), 4),
        "filename": name_hits,
        "path": path_hits,
        "content": content_hits,
        "freshness": round(freshness, 4),
        "size_signal": round(size_signal, 4),
    }


def score_row(row, terms: list[str]) -> float:
    return score_details(row, terms)["score"]


def matched_terms(row, terms: list[str]) -> list[str]:
    haystack = f"{row['name']} {row['parent']} {row['extension']} {row['snippet']}".lower()
    return [term for term in terms if term in haystack]


def match_reason(row, terms: list[str]) -> str:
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
    return ", ".join(reasons) if reasons else "metadata"


def search_files(query: str, limit: int = DEFAULT_LIMIT, extension: str | None = None) -> dict:
    limit = max(1, min(limit, 50))
    intent = query_intent(query, extension)
    since, detected_time_filter = time_window(query)
    terms = query_terms(query)

    where = []
    params: list[object] = []
    if intent["extensions"]:
        placeholders = ", ".join("?" for _ in intent["extensions"])
        where.append(f"f.extension IN ({placeholders})")
        params.extend(intent["extensions"])
    if intent["min_size"]:
        where.append("f.size >= ?")
        params.append(intent["min_size"])
    if since:
        where.append("f.modified_at >= ?")
        params.append(since)

    with session() as connection:
        count = connection.execute("SELECT COUNT(*) AS count FROM files").fetchone()["count"]
        if count == 0:
            return {
                "query": query,
                "count": 0,
                "results": [],
                "filters": {
                    "extensions": intent["extensions"],
                    "time": detected_time_filter,
                    "sort": intent["sort"],
                    "kind": intent["kind"],
                    "min_size": intent["min_size"],
                },
            }

        should_use_fts = bool(terms) and intent["sort"] == "relevance"
        if should_use_fts:
            sql = """
                SELECT f.*
                FROM files_fts
                JOIN files f ON f.rowid = files_fts.rowid
                WHERE files_fts MATCH ?
            """
            params = [fts_query(terms)] + params
            if where:
                sql += " AND " + " AND ".join(where)
            sql += " ORDER BY bm25(files_fts) LIMIT ?"
            params.append(limit * 4)
            rows = connection.execute(sql, params).fetchall()
        else:
            sql = "SELECT * FROM files f"
            if where:
                sql += " WHERE " + " AND ".join(where)
            if intent["sort"] == "size":
                sql += " ORDER BY size DESC, modified_at DESC LIMIT ?"
            elif intent["sort"] == "oldest":
                sql += " ORDER BY modified_at ASC LIMIT ?"
            else:
                sql += " ORDER BY modified_at DESC LIMIT ?"
            params.append(limit * 4)
            rows = connection.execute(sql, params).fetchall()

    if terms and not should_use_fts:
        filtered = []
        for row in rows:
            haystack = f"{row['name']} {row['parent']} {row['extension']} {row['snippet']}".lower()
            if any(term in haystack for term in terms):
                filtered.append(row)
        if filtered:
            rows = filtered

    results = []
    for row in rows:
        path = Path(row["path"])
        results.append(
            {
                "path": row["path"],
                "name": row["name"],
                "extension": row["extension"],
                "size": row["size"],
                "modified_at": row["modified_at"],
                "score": score_row(row, terms),
                "score_details": score_details(row, terms),
                "matched_terms": matched_terms(row, terms),
                "reason": match_reason(row, terms),
                "snippet": row["snippet"][:240],
                "exists": path.exists(),
            }
        )

    results.sort(key=lambda item: item["score"], reverse=True)
    payload = {
        "query": query,
        "count": len(results[:limit]),
        "results": results[:limit],
        "filters": {
            "extensions": intent["extensions"],
            "time": detected_time_filter,
            "sort": intent["sort"],
            "kind": intent["kind"],
            "min_size": intent["min_size"],
        },
    }
    record_search(query, payload["count"])
    return payload
