import asyncio
import logging
from typing import Optional

from .managers import conn_mgr
from . import queries
from ..models import PickItemEntry, PickItemEntryResponse, WSMessageType
from ..exceptions import DomainException
from .order_payload import pick_entry_responses

logger = logging.getLogger("backend.services.pick_item")

# Each query below is one transaction (T4.2); WS events are published only after it committed.


def order_picks(order_sn: str) -> list[PickItemEntryResponse]:
    """Every pick of one order, with item names (the console's History order drawer)."""
    entries = queries.order_pick_entries(order_sn)
    if entries is None:
        raise DomainException(404, "Order not found", "order_not_found", {"order_sn": order_sn})
    return pick_entry_responses(entries)


# ----------------------------------------------------------------------- contract v2
async def _change_order(query, order_sn: str, sku: str, qty: int, username: str):
    try:
        line = await asyncio.to_thread(query, order_sn, sku, qty, username)
    except LookupError as e:
        raise DomainException.from_error(404, e)
    except (
        queries.OrderClosedError,
        queries.InsufficientStockError,
        queries.PickQuantityError,
    ) as e:
        raise DomainException.from_error(409, e)

    await conn_mgr.send_to_user(WSMessageType.PICK_ITEM_ENTRIES, username=username)
    await conn_mgr.broadcast(WSMessageType.PICK_ITEM_ENTRIES, scope="admin")
    await conn_mgr.broadcast(WSMessageType.STOCKS)
    return line


async def pick_for_order(order_sn: str, sku: str, qty: int, username: str):
    return await _change_order(queries.pick_for_order, order_sn, sku, qty, username)


async def unassign_from_order(order_sn: str, sku: str, qty: int, username: str):
    return await _change_order(queries.unassign_from_order, order_sn, sku, qty, username)
