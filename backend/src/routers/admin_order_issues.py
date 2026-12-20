"""What needs attention among the orders (IMPLEMENTATION_PLAN T18.8; P-279; MARKETPLACE_DELTA
LQ1, LQ2; CATALOG_DATA_DISCUSSION CD3). Console accounts see the issues and the unmapped lines;
the technical warnings need ``marketplace.alerts`` (devs), checked here, not by the console."""

import asyncio

from fastapi import APIRouter, Depends

from ..dependencies import require_admin
from ..models import OrderAttentionResponse, User
from ..permissions import Perm, has
from ..services import queries
from ..services.redis_service import redis_mgr
from ..services.tiktok import alerts

order_issues_router = APIRouter(tags=["admin"])


@order_issues_router.get(
    "/order-issues",
    response_model=OrderAttentionResponse,
    summary="Orders that need attention",
    description=(
        "Open issues of the marketplace syncs (an unfamiliar status, a bundle, no deadline, a "
        "number another marketplace owns, an open order the marketplace no longer returns) "
        "and the lines of open orders, from every marketplace, that resolve to no item. Ids "
        "are text. Accounts with `marketplace.alerts` (devs) also get the dev-only issues and "
        "the connection warnings."
    ),
    responses={403: {"description": "Console account required"}},
)
async def get_order_issues(current_user: User = Depends(require_admin)):
    dev = has(current_user, Perm.MARKETPLACE_ALERTS)
    issues = await asyncio.to_thread(queries.open_order_issues, dev)
    unmapped = await asyncio.to_thread(queries.unmapped_open_lines)
    warnings = await alerts.current_warnings(redis_mgr) if dev else []
    return OrderAttentionResponse.model_validate(
        {
            "issues": issues,
            "unmapped": [vars(line) for line in unmapped],
            "warnings": [vars(w) for w in warnings],
        }
    )
