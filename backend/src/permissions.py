"""Roles and their permissions (T11.2, DEV_SCOPE_SPEC §2, DEV_SCOPE_DELTA DQ1, P-47).

``auth.users.scope`` holds the account's **role**. What a role may do is fixed here, in code:
not in the database and not in the token, so a change applies on the next request. Every guard
asks for a permission, never for a role name. An unknown role has no permissions.
"""

from enum import StrEnum
from typing import Protocol


class Perm(StrEnum):
    ORDERS_WORK = "orders.work"
    """Pick, scan, claim orders and do tasks as a worker (the operator apps)."""
    CONSOLE = "console"
    """Log in to the console and do everything an admin does; admin live updates."""
    SHOPEE_IP = "shopee.ip"
    """See the server IP as Shopee last saw it (DEV_SCOPE_DELTA DQ5)."""
    SHOPEE_CREDENTIALS = "shopee.credentials"
    """View and change the Shopee tokens; exchange an auth code (dev only since T11.4, DQ5)."""
    ADMINS_MANAGE = "admins.manage"
    """Create, reset and remove admin accounts (T11.3)."""
    AUDIT_READ = "audit.read"
    """Read the audit log of maintenance actions (T11.3)."""
    LOGS_READ = "logs.read"
    """Read the backend log in the console (T11.5)."""
    WAREHOUSE_IMPORT = "warehouse.import"
    """Import warehouse data from Excel (T11.6)."""
    LABELS_PRINT = "labels.print"
    """Preview, download and print item, carton and location labels (T22.3, P-311)."""
    MARKETPLACE_ALERTS = "marketplace.alerts"
    """See the marketplace connections' technical warnings: an unfamiliar platform, the
    authorization ending, a failing sync, no Tokopedia orders (T18.8, MARKETPLACE_DELTA LQ1)."""
    ROUTERS_ADMIN = "routers.admin"
    """Open routers' console as its admin through the login handoff (T24.2, UNIFIED_LOGIN_DELTA
    U1: admins edit routes there)."""
    ROUTERS_VIEW = "routers.view"
    """Open routers' console read-only (routers' ``viewer``). Defined with no role yet
    (UNIFIED_LOGIN_DELTA Q-R1, P-331)."""


# warehouse.import: admins too (DEV_SCOPE_DELTA round 3, DQ19); labels.print too
# (LABEL_PRINTING_DELTA D12); routers.admin too (UNIFIED_LOGIN_DELTA U1).
_ADMIN = frozenset(
    {
        Perm.CONSOLE,
        Perm.SHOPEE_IP,
        Perm.WAREHOUSE_IMPORT,
        Perm.LABELS_PRINT,
        Perm.ROUTERS_ADMIN,
    }
)

ROLE_PERMISSIONS: dict[str, frozenset[Perm]] = {
    "client": frozenset({Perm.ORDERS_WORK}),
    "admin": _ADMIN,
    # Above admin, in practice only the maintainer; created only by scripts.create_account
    # (DEV_SCOPE_DELTA DQ2-DQ4). Everything an admin does, never orders.
    "dev": _ADMIN
    | {
        Perm.SHOPEE_CREDENTIALS,
        Perm.ADMINS_MANAGE,
        Perm.AUDIT_READ,
        Perm.LOGS_READ,
        Perm.MARKETPLACE_ALERTS,
    },
}

# The roles the database accepts (CHECK ck_users_scope, T11.3, P-48).
ROLES = ("client", "admin", "dev")


class HasScope(Protocol):
    scope: str


def permissions_of(role: str | None) -> frozenset[Perm]:
    return ROLE_PERMISSIONS.get(role or "", frozenset())


def roles_with(perm: Perm) -> list[str]:
    """The roles that have ``perm``, for database filters (sorted, so queries are stable)."""
    return sorted(role for role, perms in ROLE_PERMISSIONS.items() if perm in perms)


def has(who: "HasScope | str | None", perm: Perm) -> bool:
    """``who``: a user (anything with ``scope``) or a role name."""
    role = who if isinstance(who, str) or who is None else who.scope
    return perm in permissions_of(role)


def routers_role(who: "HasScope | str | None") -> str | None:
    """The role routers gives this account (P-331): ``admin`` wins over ``view``; ``None``
    means no access to routers."""
    if has(who, Perm.ROUTERS_ADMIN):
        return "admin"
    if has(who, Perm.ROUTERS_VIEW):
        return "view"
    return None
