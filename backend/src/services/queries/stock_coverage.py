"""Location coverage of the parts that sell (IMPLEMENTATION_PLAN T13.2, P-80; V2_STOCK_DELTA
rounds 7-9, MQ9, MQ14).

The working set is what the orders of the last ``days`` (by ``ship_by``) need, resolved the way
``catalog.order_leaves`` resolves an order line: through its listing's marketplace BOM when
there is one, otherwise through the line's own SKU, then through the standard BOM down to parts.
A part is *located* when it has stock (> 0) at a location. One SQL statement: a recursive CTE,
so the whole catalogue is never loaded into Python.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from sqlalchemy import text

from .engine import get_db

# Matches catalog.Catalog: listing_id = model_id or item_id; sku = model_sku or item_sku (empty = none);
# an assembled item is a standard BOM header with at least one detail; a marketplace header
# without details yields no part. UNION on (line, sku) ends BOM cycles.
_PARTS_SOLD = text(
    """
WITH RECURSIVE lines AS (
  SELECT l.id AS line_id, o.source,
         coalesce(l.model_id, l.item_id) AS listing_id,
         coalesce(nullif(l.model_sku, ''), nullif(l.item_sku, '')) AS sku
  FROM marketplace.order_lines l
  JOIN marketplace.orders o ON o.order_sn = l.order_sn
  WHERE o.ship_by > now() - make_interval(days => :days)
), seeds(line_id, sku) AS (
  SELECT lines.line_id, d.component_sku
  FROM lines JOIN warehouse.listing_bom_parts d
    ON d.source = lines.source AND d.listing_id = lines.listing_id
  UNION
  SELECT lines.line_id, lines.sku FROM lines
  WHERE lines.sku IS NOT NULL
    AND NOT EXISTS (SELECT 1 FROM warehouse.listing_boms m
                    WHERE m.source = lines.source AND m.listing_id = lines.listing_id)
), parts(line_id, sku) AS (
  SELECT line_id, sku FROM seeds
  UNION
  SELECT parts.line_id, d.component_sku
  FROM parts
  JOIN warehouse.bom_headers h ON h.sku = parts.sku
  JOIN warehouse.bom_details d ON d.bom_header_id = h.id
), sold AS (
  SELECT p.sku, count(DISTINCT p.line_id) AS lines
  FROM parts p
  WHERE NOT EXISTS (SELECT 1 FROM warehouse.bom_headers h
                    JOIN warehouse.bom_details d ON d.bom_header_id = h.id
                    WHERE h.sku = p.sku)
  GROUP BY p.sku
)
SELECT s.sku, i.item_name, s.lines,
       EXISTS (SELECT 1 FROM warehouse.stocks st
               WHERE st.sku = s.sku AND st.stock > 0
                 AND coalesce(trim(st.location), '') <> '') AS located,
       coalesce((SELECT sum(st.stock) FROM warehouse.stocks st
                 WHERE st.sku = s.sku AND coalesce(trim(st.location), '') = ''), 0) AS unlocated_qty
FROM sold s LEFT JOIN warehouse.items i ON i.sku = s.sku
ORDER BY s.lines DESC, s.sku
"""
)


@dataclass(frozen=True)
class SoldPart:
    sku: str
    item_name: Optional[str]
    lines: int
    """Order lines in the window that need this part."""
    located: bool
    unlocated_qty: int
    """Stock recorded without a location (normally 0 after T13.1)."""


@dataclass(frozen=True)
class Coverage:
    days: int
    sold: int
    located: int
    unrecorded: list[SoldPart]
    """The parts sold without located stock, most needed first."""


def parts_sold(days: int = 90) -> list[SoldPart]:
    with get_db() as db:
        rows = db.execute(_PARTS_SOLD, {"days": days}).all()
    return [
        SoldPart(r.sku, r.item_name, r.lines, bool(r.located), int(r.unlocated_qty)) for r in rows
    ]


def location_coverage(days: int = 90) -> Coverage:
    parts = parts_sold(days)
    return Coverage(
        days=days,
        sold=len(parts),
        located=sum(p.located for p in parts),
        unrecorded=[p for p in parts if not p.located],
    )
