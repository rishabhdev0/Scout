from __future__ import annotations

import time

from storage import session


def record_search(query: str, result_count: int) -> None:
    with session() as connection:
        connection.execute(
            "INSERT INTO search_history(query, result_count, created_at) VALUES (?, ?, ?)",
            (query, result_count, time.time()),
        )


def search_history(limit: int = 20) -> dict:
    limit = max(1, min(limit, 100))
    with session() as connection:
        rows = connection.execute(
            """
            SELECT query, result_count, created_at
            FROM search_history
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return {"count": len(rows), "results": [dict(row) for row in rows]}


def clear_history() -> dict:
    with session() as connection:
        row = connection.execute("SELECT COUNT(*) AS count FROM search_history").fetchone()
        connection.execute("DELETE FROM search_history")
    return {"removed": row["count"]}
