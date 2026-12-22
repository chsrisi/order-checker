"""Create, list or revoke a sister service's key (IMPLEMENTATION_PLAN T24.1, UNIFIED_LOGIN_DELTA
U3, P-333). The **only** way to issue one:

    docker compose -f compose.yaml -f compose.prod.yaml exec server \\
        python -m scripts.create_service_key --name routers \\
        --scope auth.handoff.redeem --scope auth.introspect

The key (``ocs_<id>.<secret>``) is printed **once**; only its hash is stored. Hand it to the
sister service's secret file (OPERATIONS "Service keys"). ``--audience`` defaults to
``ROUTERS_AUDIENCE``. ``--list`` shows the keys without secrets; ``--revoke <id>`` ends one at
once. Creating and revoking are written to the audit log with actor ``cli``.
"""

import argparse
import sys

from src.config import ROUTERS_AUDIENCE
from src.services import queries, service_key_service

CLI_ACTOR = "cli"


def _fmt(when) -> str:
    return when.strftime("%Y-%m-%d %H:%M") if when else "-"


def main(argv: list[str] | None = None) -> str:
    parser = argparse.ArgumentParser(description="Create, list or revoke a service key.")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--name", help="create a key for this service (for example routers)")
    action.add_argument("--revoke", metavar="ID", help="revoke the key with this id")
    action.add_argument("--list", action="store_true", help="list keys (no secrets)")
    parser.add_argument(
        "--scope",
        action="append",
        choices=service_key_service.SCOPES,
        default=[],
        help="a scope for the new key; repeat for several",
    )
    parser.add_argument("--audience", default=ROUTERS_AUDIENCE)
    args = parser.parse_args(argv)

    if args.list:
        rows = queries.list_service_keys()
        if not rows:
            return "no service keys"
        return "\n".join(
            f"{r.id}  {r.name}  {r.audience}  {','.join(r.scopes or [])}  "
            f"created {_fmt(r.created_at)}  used {_fmt(r.last_used_at)}  "
            f"{'revoked ' + _fmt(r.revoked_at) if r.revoked_at else 'live'}"
            for r in rows
        )

    if args.revoke:
        row = queries.get_service_key(args.revoke)
        ok = queries.revoke_service_key(args.revoke)
        queries.record_audit(
            CLI_ACTOR,
            "service_key.revoke",
            target=args.revoke,
            inputs={"name": row.name if row else None},
            ok=ok,
            result=None if ok else "unknown or already revoked",
        )
        if not ok:
            raise SystemExit(f"No live service key with id {args.revoke!r}")
        return f"service key {args.revoke} revoked"

    if not args.scope:
        raise SystemExit("Give at least one --scope")
    try:
        key_id, full_key = service_key_service.create_key(args.name, args.audience, args.scope)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    queries.record_audit(
        CLI_ACTOR,
        "service_key.create",
        target=key_id,
        inputs={"name": args.name, "audience": args.audience, "scopes": sorted(set(args.scope))},
    )
    return (
        f"service key {key_id} created for {args.name!r} ({args.audience})\n"
        "Shown once; store it now:\n"
        f"{full_key}"
    )


if __name__ == "__main__":
    print(main())
    sys.exit(0)
