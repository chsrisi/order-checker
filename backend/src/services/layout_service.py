"""The warehouse layout as served (IMPLEMENTATION_PLAN T13.6, P-87; T13.5 for the data).

Reads ``warehouse-layout.json`` and ``cluster-locations.json`` from ``WAREHOUSE_DATA_DIR``,
validates them together, merges the cluster locations and labels into the layout and keeps the
answer until either file changes (by size and modification time). The ETag is a hash of the
served bytes. A pair that fails validation is never served, not even partly: the route answers
503 until the files are fixed.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from dataclasses import dataclass
from pathlib import Path

from .. import config
from ..domain import layout_data

logger = logging.getLogger("backend.services.layout_service")

LAYOUT_FILE = "warehouse-layout.json"
CLUSTERS_FILE = "cluster-locations.json"
MAP_FILE = "denah-gudang-a4.pdf"  # the printed map: page 1 left wall, page 2 right wall


class LayoutMissing(LookupError):
    pass


class LayoutInvalid(ValueError):
    pass


@dataclass(frozen=True)
class ServedLayout:
    body: bytes
    etag: str
    labels: layout_data.LabelIndex


_lock = threading.Lock()
_cache: tuple[tuple, ServedLayout] | None = None


def _directory() -> Path:
    return Path(config.WAREHOUSE_DATA_DIR or "data/warehouse")


def _stamp(path: Path) -> tuple[int, int]:
    st = path.stat()
    return st.st_size, st.st_mtime_ns


def current() -> ServedLayout:
    """The merged layout; raises :class:`LayoutMissing` or :class:`LayoutInvalid`."""
    global _cache
    base = _directory()
    layout_path, clusters_path = base / LAYOUT_FILE, base / CLUSTERS_FILE
    try:
        key = (str(base), _stamp(layout_path), _stamp(clusters_path))
    except FileNotFoundError as exc:
        raise LayoutMissing(f"{exc.filename} not found") from exc
    with _lock:
        if _cache and _cache[0] == key:
            return _cache[1]
        try:
            layout = json.loads(layout_path.read_text(encoding="utf-8"))
            clusters = json.loads(clusters_path.read_text(encoding="utf-8"))
            layout_data.validate(layout, clusters)
        except (ValueError, OSError) as exc:  # LayoutError and JSONDecodeError are ValueErrors
            logger.error("warehouse layout refused: %s", exc)
            raise LayoutInvalid(str(exc)) from exc
        merged = layout_data.merge(layout, clusters)
        body = json.dumps(merged, separators=(",", ":"), ensure_ascii=False).encode()
        served = ServedLayout(
            body=body,
            etag='"' + hashlib.sha256(body).hexdigest()[:32] + '"',
            labels=layout_data.LabelIndex(merged),
        )
        _cache = (key, served)
        return served


def label_lookup():
    """``location -> label or None``; labels are a convenience, so a missing or invalid layout
    gives no labels instead of an error (T13.7)."""
    try:
        return current().labels.label
    except LayoutMissing, LayoutInvalid:
        return lambda _location: None


def map_locations() -> list[str]:
    """Every location on the map, in code order; none without a (valid) layout."""
    try:
        return current().labels.locations
    except LayoutMissing, LayoutInvalid:
        return []


def map_pdf() -> bytes:
    """The A4 map to print (LABEL_PRINTING_DELTA D36); raises :class:`LayoutMissing`."""
    try:
        return (_directory() / MAP_FILE).read_bytes()
    except FileNotFoundError as exc:
        raise LayoutMissing(f"{MAP_FILE} not found") from exc


def reset_cache() -> None:
    global _cache
    with _lock:
        _cache = None
