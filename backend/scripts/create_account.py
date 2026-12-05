"""Create a console account, or reset its password (IMPLEMENTATION_PLAN T11.3, DEV_SCOPE_DELTA
DQ2, P-55). The **only** way to create a dev account:

    docker compose -f compose.yaml -f compose.prod.yaml exec server \\
        python -m scripts.create_account <username> --role dev

The password is asked twice on the terminal, never taken from the command line or an env var.
An existing account is refused unless ``--reset`` (same role) sets a new password and ends its
sessions. Every run is written to the audit log with actor ``cli``.
"""

import argparse
import getpass
import sys

from src.exceptions import DomainException
from src.services import account_service, queries


def ask_password(prompt=getpass.getpass) -> str:
    first = prompt("Password: ")
    if first != prompt("Again: "):
        raise SystemExit("The two passwords differ; nothing changed")
    return first


def main(argv: list[str] | None = None, prompt=getpass.getpass) -> str:
    parser = argparse.ArgumentParser(description="Create or reset a console account.")
    parser.add_argument("username")
    parser.add_argument("--role", choices=account_service.CREATABLE_ROLES, required=True)
    parser.add_argument(
        "--reset", action="store_true", help="set a new password for an existing account"
    )
    args = parser.parse_args(argv)

    existing = queries.get_user_data(args.username)
    if existing is not None and not args.reset:
        raise SystemExit(f"{args.username!r} exists ({existing.scope}); use --reset to change it")
    if existing is None and args.reset:
        raise SystemExit(f"No account named {args.username!r}")
    if existing is not None and existing.scope != args.role:
        raise SystemExit(f"{args.username!r} is {existing.scope!r}, not {args.role!r}")

    password = ask_password(prompt)
    try:
        if args.reset:
            account_service.reset_password_sync(
                args.username, password, account_service.CLI_ACTOR, role=args.role
            )
            return f"password reset for {args.role} {args.username!r}; its sessions ended"
        account_service.create_account_sync(
            args.username, password, args.role, account_service.CLI_ACTOR
        )
        return f"{args.role} account {args.username!r} created"
    except DomainException as exc:
        raise SystemExit(str(exc.detail)) from exc


if __name__ == "__main__":
    print(main())
    sys.exit(0)
