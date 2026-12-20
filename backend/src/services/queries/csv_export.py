import csv
import io
from collections.abc import Callable
from typing import Optional

from sqlalchemy import select
from ...models import OutboundItem, Stock, WarehouseItem
from ...timezone import business_time
from .engine import get_db


def get_export_scans_csv() -> str:
    with get_db() as db:
        items = (
            db.execute(select(OutboundItem).order_by(OutboundItem.created_at.desc()))
            .scalars()
            .all()
        )
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "ID",
                "Content",
                "User",
                "Scanned At",
                "Closed",
                "Closed At",
                "Tags",
            ]
        )
        for item in items:
            writer.writerow(
                [
                    item.id,
                    item.content,
                    item.owner_user,
                    business_time(item.created_at).isoformat() if item.created_at else "",
                    item.closed,
                    business_time(item.closed_at).isoformat() if item.closed_at else "",
                    ",".join(item.tags or []),
                ]
            )
        return output.getvalue()


def _no_label(_location: Optional[str]) -> Optional[str]:
    return None


def get_export_stocks_csv(label_of: Callable[[Optional[str]], Optional[str]] = _no_label) -> str:
    """Stock rows as CSV; ``label_of`` gives a location's readable label (T13.7, P-89: from the
    warehouse layout, ``layout_service.label_lookup``)."""
    with get_db() as db:
        stocks = db.execute(
            select(
                Stock.id,
                Stock.sku,
                Stock.stock,
                Stock.location,
                WarehouseItem.item_name,
            )
            .outerjoin(WarehouseItem, Stock.sku == WarehouseItem.sku)
            .order_by(Stock.sku)
        ).all()

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["ID", "SKU", "Item Name", "Stock", "Location", "Location Label"])
        for s in stocks:
            writer.writerow(
                [
                    s.id,
                    s.sku,
                    s.item_name or "",
                    s.stock,
                    s.location or "",
                    label_of(s.location) or "",
                ]
            )
        return output.getvalue()
