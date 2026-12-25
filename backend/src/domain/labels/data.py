"""The values on a label: cleaned once (P-313, LP6) and the code payload checked (P-307)."""

from __future__ import annotations

import re
from typing import Any, Mapping

from .model import format_fields

TEXT_LIMIT = 120
_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
# What a value may hold to go into a code: no `*` (the Access separator), no `^` / `~` (ZPL
# commands), no `>` (Code 128 subset switches in ZPL), no quotes or backslashes.
PAYLOAD_VALUE = re.compile(r"^[A-Za-z0-9 _\-./:#+,()&]*$")
PAYLOAD_LIMIT = 80
_PLAIN_NUMBER = re.compile(r"^\d+(?:[.,]\d+)?$")


def clean(value: Any, limit: int = TEXT_LIMIT) -> str:
    """Text safe for every renderer: no control characters, no ZPL command prefixes, single
    spaces, at most ``limit`` characters."""
    if value is None:
        return ""
    if isinstance(value, float):
        value = number(value)
    text = _CTRL.sub(" ", str(value)).replace("^", " ").replace("~", " ")
    return " ".join(text.split())[:limit]


def number(value: float | int | None) -> str:
    """``50.0`` → ``50``; ``2.5`` → ``2.5``."""
    if value is None:
        return ""
    if float(value).is_integer():
        return str(int(value))
    return f"{value:g}"


def packs_per_carton(qty_per_box: str | None, qty_per_pack: float | None) -> str:
    """Packs in a carton, only when ``qty_per_box`` is a plain number that ``qty_per_pack``
    divides (LABEL_PRINTING_DELTA D9: the column also holds ``20x50`` and the like)."""
    if not qty_per_box or not qty_per_pack or qty_per_pack <= 0:
        return ""
    box = qty_per_box.strip()
    if not _PLAIN_NUMBER.match(box):
        return ""
    ratio = float(box.replace(",", ".")) / qty_per_pack
    return str(int(ratio)) if ratio >= 1 and ratio.is_integer() else ""


def item_fields(item: Mapping[str, Any], kind: str, overrides: Mapping[str, Any]) -> dict[str, str]:
    """An item's values for an item or carton label; ``overrides`` are typed on the page and
    win over the item's (an empty override clears the value)."""
    qty_per_pack = item.get("qty_per_pack")
    qty_per_box = clean(item.get("qty_per_box"))
    out = {
        "sku": clean(item.get("sku")),
        "name": clean(item.get("item_name")),
        "desc": clean(item.get("desc_label")) or clean(item.get("item_name")),
        # Item labels count the pack, carton labels the carton (D9).
        "qty": number(qty_per_pack) if kind == "item" else qty_per_box,
        "uom": clean(item.get("uom")),
        "category": clean(item.get("category")),
        "note": clean(item.get("label_note")),
        "qty_per_box": qty_per_box,
        "qty_per_pack": number(qty_per_pack),
        "packs_per_carton": packs_per_carton(qty_per_box, qty_per_pack),
        "whole_uom": clean(item.get("whole_uom")),
        "whole_deno": number(item.get("whole_deno")),
        "location": clean(item.get("location")),
    }
    for key, value in overrides.items():
        out[key] = clean(value)
    # Each location as "name · code" when the warehouse map names it, else the code alone; an
    # item stocked in several places lists them all (``location`` joins them with ", ").
    names: Mapping[str, str | None] = item.get("location_names") or {}
    codes = location_codes(out["location"])
    named = [(c, clean(names.get(c))) for c in codes]
    out["location_name"] = ", ".join(n for _, n in named if n)
    out["location_label"] = ", ".join(f"{n} · {c}" if n else c for c, n in named)
    return out


def location_codes(location: str) -> list[str]:
    """The codes in an item's ``location`` (several are joined with ", ")."""
    return [c.strip() for c in location.split(",") if c.strip()]


def payload(fmt: str, fields: Mapping[str, str]) -> tuple[str, str | None]:
    """The code's content and an error, if a value can't go into a code."""
    for name in format_fields(fmt):
        value = fields.get(name, "")
        if not value:
            return "", f"{name} is empty, the code needs it"
        if not PAYLOAD_VALUE.match(value):
            return "", f"{name} {value!r} has a character a code can't carry (* ^ ~ > or non-ASCII)"
    value = fmt.format_map({k: fields.get(k, "") for k in format_fields(fmt)})
    if len(value) > PAYLOAD_LIMIT:
        return "", f"the code would be {len(value)} characters, at most {PAYLOAD_LIMIT}"
    return value, None
