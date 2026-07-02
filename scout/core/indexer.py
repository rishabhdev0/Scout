from __future__ import annotations

import argparse
import fnmatch
import os
import time
from pathlib import Path

from config import (
    MAX_INDEXABLE_FILE_BYTES,
    MAX_TEXT_BYTES,
    PRIVATE_EXTENSIONS,
    PRIVATE_FILE_NAMES,
    PRIVATE_NAME_PARTS,
    SKIP_DIRS,
    TEXT_EXTENSIONS,
)
from storage import session


SCOUTIGNORE = ".scoutignore"


def load_ignore_patterns(root: Path) -> list[str]:
    ignore_file = root / SCOUTIGNORE
    if not ignore_file.exists():
        return []
    try:
        lines = ignore_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    patterns = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        patterns.append(stripped.replace("\\", "/"))
    return patterns


def ignored_by_patterns(path: Path, root: Path, patterns: list[str]) -> bool:
    if not patterns:
        return False
    try:
        relative = path.relative_to(root).as_posix()
    except ValueError:
        relative = path.as_posix()
    name = path.name
    for pattern in patterns:
        normalized = pattern.rstrip("/")
        if fnmatch.fnmatch(relative, normalized) or fnmatch.fnmatch(name, normalized):
            return True
        if "/" not in normalized and any(part == normalized for part in Path(relative).parts):
            return True
        if fnmatch.fnmatch(relative, f"{normalized}/**"):
            return True
    return False


def should_skip(path: Path) -> bool:
    return any(part in SKIP_DIRS for part in path.parts)


def is_private_file(path: Path) -> bool:
    lowered = path.name.lower()
    if lowered in PRIVATE_FILE_NAMES:
        return True
    if path.suffix.lower() in PRIVATE_EXTENSIONS:
        return True
    return any(part in lowered for part in PRIVATE_NAME_PARTS)


def is_large_file(path: Path, max_size: int) -> bool:
    try:
        return path.stat().st_size > max_size
    except OSError:
        return True


def read_snippet(path: Path, include_private: bool = False) -> str:
    if is_private_file(path) and not include_private:
        return ""
    if path.suffix.lower() not in TEXT_EXTENSIONS:
        return ""
    try:
        data = path.read_bytes()[:MAX_TEXT_BYTES]
        text = data.decode("utf-8", errors="ignore")
    except OSError:
        return ""
    return " ".join(text.split())


def upsert_file(cursor, path: Path, include_private: bool = False) -> bool:
    stat = path.stat()
    absolute = str(path.resolve())
    existing = cursor.execute(
        "SELECT size, modified_at FROM files WHERE path = ?",
        (absolute,),
    ).fetchone()
    if existing and existing["size"] == stat.st_size and existing["modified_at"] == stat.st_mtime:
        return False

    cursor.execute(
        """
        INSERT INTO files(path, name, parent, extension, size, modified_at, indexed_at, snippet)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(path) DO UPDATE SET
            name = excluded.name,
            parent = excluded.parent,
            extension = excluded.extension,
            size = excluded.size,
            modified_at = excluded.modified_at,
            indexed_at = excluded.indexed_at,
            snippet = excluded.snippet
        """,
        (
            absolute,
            path.name,
            str(path.parent.resolve()),
            path.suffix.lower(),
            stat.st_size,
            stat.st_mtime,
            time.time(),
            read_snippet(path, include_private=include_private),
        ),
    )
    return True


def remove_missing(cursor, root: Path) -> int:
    root_text = str(root.resolve())
    rows = cursor.execute(
        "SELECT path FROM files WHERE path = ? OR path LIKE ?",
        (root_text, root_text + os.sep + "%"),
    ).fetchall()
    removed = 0
    for row in rows:
        if not Path(row["path"]).exists():
            cursor.execute("DELETE FROM files WHERE path = ?", (row["path"],))
            removed += 1
    return removed


def index_path(target: str, include_private: bool = False, max_file_bytes: int = MAX_INDEXABLE_FILE_BYTES) -> dict:
    root = Path(target).expanduser().resolve()
    if not root.exists():
        raise FileNotFoundError(f"Path does not exist: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Path is not a directory: {root}")

    scanned = indexed = skipped = failed = skipped_private = skipped_large = skipped_ignored = 0
    ignore_patterns = load_ignore_patterns(root)
    with session() as connection:
        cursor = connection.cursor()
        removed = remove_missing(cursor, root)
        for current_root, dirnames, filenames in os.walk(root):
            current = Path(current_root)
            dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS]
            dirnames[:] = [name for name in dirnames if not ignored_by_patterns(current / name, root, ignore_patterns)]
            if should_skip(current):
                skipped += len(filenames)
                continue
            for filename in filenames:
                scanned += 1
                path = current / filename
                if should_skip(path):
                    skipped += 1
                    continue
                if ignored_by_patterns(path, root, ignore_patterns):
                    skipped_ignored += 1
                    skipped += 1
                    continue
                try:
                    if is_private_file(path) and not include_private:
                        skipped_private += 1
                        skipped += 1
                        continue
                    if is_large_file(path, max_file_bytes):
                        skipped_large += 1
                        skipped += 1
                        continue
                    if upsert_file(cursor, path, include_private=include_private):
                        indexed += 1
                    else:
                        skipped += 1
                except OSError:
                    failed += 1
        total = cursor.execute("SELECT COUNT(*) AS count FROM files").fetchone()["count"]

    return {
        "root": str(root),
        "scanned": scanned,
        "indexed": indexed,
        "skipped": skipped,
        "failed": failed,
        "skipped_private": skipped_private,
        "skipped_large": skipped_large,
        "skipped_ignored": skipped_ignored,
        "ignore_patterns": ignore_patterns,
        "max_file_bytes": max_file_bytes,
        "include_private": include_private,
        "removed": removed,
        "total": total,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Index local files for Scout.")
    parser.add_argument("path", help="Folder to index")
    parser.add_argument("--include-private", action="store_true", help="Index private-looking files such as .env")
    parser.add_argument("--max-file-bytes", type=int, default=MAX_INDEXABLE_FILE_BYTES, help="Skip files larger than this")
    args = parser.parse_args()
    print(index_path(args.path, include_private=args.include_private, max_file_bytes=args.max_file_bytes))


if __name__ == "__main__":
    main()
