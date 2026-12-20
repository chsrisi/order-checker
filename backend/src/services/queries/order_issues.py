"""What needs somebody's attention among the orders (IMPLEMENTATION_PLAN T18.8, P-279, CD3)."""

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ...models import MarketplaceOrder, MarketplaceOrderIssue
from .catalog import UnmappedLine, unmapped_lines
from ...domain.tiktok_mapping import NEEDS_ATTENTION, UNKNOWN_PLATFORM
from .engine import get_db
from .orders import ACTIVE_ORDER_STATUSES

# Technical, for devs only (MARKETPLACE_DELTA LQ1): an admin can do nothing about them.
DEV_ONLY_REASONS = frozenset({UNKNOWN_PLATFORM})


def open_order_issues(include_dev: bool) -> list[dict]:
    """Open issues, newest first, with the stored order's platform where there is one."""
    with get_db() as db:
        rows = db.execute(
            select(MarketplaceOrderIssue, MarketplaceOrder.platform)
            .outerjoin(
                MarketplaceOrder, MarketplaceOrder.order_sn == MarketplaceOrderIssue.order_id
            )
            .where(MarketplaceOrderIssue.resolved_at.is_(None))
            .order_by(MarketplaceOrderIssue.first_seen.desc(), MarketplaceOrderIssue.id.desc())
        ).all()
        return [
            {
                "source": issue.source,
                "order_sn": issue.order_id,
                "reason": issue.reason,
                "detail": issue.detail,
                "first_seen": issue.first_seen,
                "last_seen": issue.last_seen,
                "platform": platform,
                "stored": platform is not None,
            }
            for issue, platform in rows
            if include_dev or issue.reason not in DEV_ONLY_REASONS
        ]


def unmapped_open_lines() -> list[UnmappedLine]:
    """Lines of orders still to be picked, from every marketplace, that resolve to no item."""
    with get_db() as db:
        orders = list(
            db.execute(
                select(MarketplaceOrder)
                .where(
                    MarketplaceOrder.done == False,  # noqa: E712
                    MarketplaceOrder.status.in_((*ACTIVE_ORDER_STATUSES, NEEDS_ATTENTION)),
                )
                .options(selectinload(MarketplaceOrder.item_list))
                .order_by(MarketplaceOrder.ship_by, MarketplaceOrder.order_sn)
            ).scalars()
        )
        return unmapped_lines(db, orders)
