"""Read the backend log for the dev console (T11.5, DEV_SCOPE_DELTA DQ10-DQ11, P-54).

Only ``$LOG_DIR/backend.log`` and its rotated copies (``backend.log.1`` … ``.N``) are read,
newest line first, straight from the end of each file. A page cursor names a file by its inode
and a byte offset, so it survives a rotation (the rotated file keeps its inode under a new
name). Every returned entry is masked: JWTs, Shopee partner keys, and the values of keys or
``key=value`` pairs whose name mentions a token, password, secret, key or sign.
"""

import json
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

from ..config import get_config_int, get_config_value

logger = logging.getLogger("backend.services.logs")

LEVELS = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40, "CRITICAL": 50}
MAX_LIMIT = 500
BLOCK = 64 * 1024
# Stop a filtered search after this many lines without filling the page (one call stays cheap).
SCAN_BUDGET = 200_000

MASK = "***"
_NAMES = r"token|password|passwd|secret|(?<![a-z])key|(?<![a-z])sign(?![a-z])"
_SECRET_NAME = re.compile(rf"({_NAMES})", re.IGNORECASE)
_JWT = re.compile(r"\beyJ[\w-]{4,}\.[\w-]{4,}\.[\w-]+")
_SHOPEE_KEY = re.compile(r"\bshpk[0-9A-Za-z]{4,}")
_PAIR = re.compile(
    rf"(?P<name>[\w.-]*(?:{_NAMES})[\w.-]*)"
    r"(?P<sep>[\"']?\s*[=:]\s*[\"']?)(?P<value>[^\s&\"',;}]+)",
    re.IGNORECASE,
)


def mask_text(text: str) -> str:
    text = _JWT.sub(MASK, text)
    text = _SHOPEE_KEY.sub(MASK, text)
    return _PAIR.sub(lambda m: f"{m['name']}{m['sep']}{MASK}", text)


def mask(value: Any, name: str = "") -> Any:
    if isinstance(value, dict):
        return {k: mask(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [mask(v, name) for v in value]
    if name and _SECRET_NAME.search(name) and value not in (None, "", "-"):
        return MASK
    if isinstance(value, str):
        return mask_text(value)
    return value


def log_files() -> list[Path]:
    """``backend.log`` then ``.1`` … ``.N``, newest first; missing ones skipped."""
    directory = Path(get_config_value("LOG_DIR", "temp/logs") or "temp/logs")
    count = get_config_int("LOG_BACKUP_COUNT", 5)
    names = ["backend.log"] + [f"backend.log.{n}" for n in range(1, count + 1)]
    return [directory / n for n in names if (directory / n).is_file()]


def _reverse_lines(path: Path, end: int | None) -> Iterator[tuple[int, bytes]]:
    """``(start offset, line)`` from ``end`` (default: the end of the file) back to the start."""
    with path.open("rb") as handle:
        handle.seek(0, os.SEEK_END)
        position = handle.tell() if end is None else min(end, handle.tell())
        tail = b""
        while position > 0:
            size = min(BLOCK, position)
            position -= size
            handle.seek(position)
            chunk = handle.read(size) + tail
            lines = chunk.split(b"\n")
            # lines[0] may continue in the previous block; the rest are whole lines.
            tail = lines[0]
            starts = []
            cursor = position + len(tail) + 1
            for line in lines[1:]:
                starts.append((cursor, line))
                cursor += len(line) + 1
            for start, line in reversed(starts):
                if line.strip():
                    yield start, line
        if tail.strip():
            yield 0, tail


@dataclass
class Filters:
    level: str | None = None
    logger_prefix: str | None = None
    text: str | None = None
    request_id: str | None = None

    def match(self, entry: dict[str, Any]) -> bool:
        if self.level and LEVELS.get(str(entry.get("level", "")).upper(), 0) < LEVELS[self.level]:
            return False
        if self.logger_prefix and not str(entry.get("logger", "")).startswith(self.logger_prefix):
            return False
        if self.request_id and entry.get("request_id") != self.request_id:
            return False
        if self.text and self.text.lower() not in json.dumps(entry, default=str).lower():
            return False
        return True


def _parse(line: bytes) -> dict[str, Any]:
    text = line.decode("utf-8", errors="replace")
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except ValueError:
        pass
    # A text-format line (LOG_FORMAT=text) or anything else: shown raw.
    level = next((name for name in LEVELS if f" {name} " in f" {text} "), None)
    return {"message": text, "level": level, "raw": True}


def _cursor(path: Path, offset: int) -> str:
    return f"{path.stat().st_ino}:{offset}"


def _resume(files: list[Path], before: str | None) -> tuple[int, int | None]:
    """Which file (index) and offset a page starts at; an unknown cursor starts from the top."""
    if not before:
        return 0, None
    try:
        inode, offset = (int(part) for part in before.split(":", 1))
    except ValueError:
        return 0, None
    for index, path in enumerate(files):
        if path.stat().st_ino == inode:
            return index, offset
    return len(files), None  # the file rotated away: nothing older is left


def read(filters: Filters, before: str | None = None, limit: int = 200) -> dict[str, Any]:
    """``{"entries": [...], "next": cursor | None}``, newest first, masked."""
    limit = max(1, min(limit, MAX_LIMIT))
    files = log_files()
    start_index, start_offset = _resume(files, before)
    entries: list[dict[str, Any]] = []
    scanned = 0
    for index in range(start_index, len(files)):
        path = files[index]
        end = start_offset if index == start_index else None
        for offset, line in _reverse_lines(path, end):
            scanned += 1
            entry = _parse(line)
            if filters.match(entry):
                entries.append({**mask(entry), "cursor": _cursor(path, offset)})
                if len(entries) == limit:
                    return {"entries": entries, "next": _cursor(path, offset)}
            if scanned >= SCAN_BUDGET:
                return {"entries": entries, "next": _cursor(path, offset)}
    return {"entries": entries, "next": None}
