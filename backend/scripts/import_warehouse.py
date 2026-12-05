"""Import warehouse data from an Excel workbook (IMPLEMENTATION_PLAN T11.6, DEV_SCOPE_DELTA
DQ7-DQ9; replaces ``docs/archive/legacy/db_helper.py``).

    docker compose -f compose.yaml -f compose.prod.yaml exec server \\
        python -m scripts.import_warehouse /data/imports/master.xlsx items [--seed] [--apply]

A dry run unless ``--apply``: the same checks and counts, nothing written. Targets: ``items``,
``stocks``, ``bom``, ``bom_marketplace``, ``shopee_items``, ``all`` (the legacy aliases such as
``mp`` or ``msbarang`` work too). ``--seed`` replaces the tables the workbook has sheets for;
outside development a seed apply also needs ``--confirm <target>``. ``--sheet part=Name`` picks
a sheet by hand (parts: items, stocks, bom_headers, bom_details, mp_headers, mp_details,
shopee_items). ``--json`` prints the report the console shows. Exit code 1 when it found errors.
The same service as Warehouse → Import in the console; audited with actor ``cli``.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from src.exceptions import DomainException
from src.services import import_service
from src.services.redis_service import redis_mgr

ACTOR = "cli"


def _target(value: str) -> str:
    target = import_service.ALIASES.get(value.strip().lower())
    if target is None:
        raise argparse.ArgumentTypeError(
            f"unknown target {value!r}; use one of {', '.join(import_service.TARGETS)}"
        )
    return target


def _sheet(value: str) -> tuple[str, str]:
    part, _, name = value.partition("=")
    if part not in import_service.PARTS or not name:
        raise argparse.ArgumentTypeError(
            f"--sheet takes part=Name, part one of {', '.join(import_service.PARTS)}"
        )
    return part, name


def describe(report: dict) -> str:
    lines = [
        f"{'APPLIED' if report['applied'] else 'DRY RUN (nothing written)'}: "
        f"{report['target']} ({report['mode']})",
        *(f"  sheet {part}: {name}" for part, name in report["sheets"].items()),
    ]
    for table, c in report["tables"].items():
        lines.append(
            f"  {table:36} read {c['read']}, skipped {c['skipped']}, inserted {c['inserted']}, "
            f"updated {c['updated']}, deleted {c['deleted']}"
        )
    for kind in ("errors", "warnings"):
        for issue in report[kind]:
            shown = ", ".join(issue["values"])
            lines.append(
                f"  {kind[:-1].upper()} {issue['code']} ({issue['part'] or '-'}): "
                f"{issue['count']}{': ' + shown if shown else ''}"
            )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> tuple[str, int]:
    parser = argparse.ArgumentParser(description="Import warehouse data from Excel.")
    parser.add_argument("file", type=Path)
    parser.add_argument("target", type=_target)
    parser.add_argument("--seed", action="store_true", help="replace instead of update")
    parser.add_argument("--apply", action="store_true", help="write (default: dry run)")
    parser.add_argument("--confirm", help="the target's name, for a seed outside development")
    parser.add_argument("--sheet", type=_sheet, action="append", default=[])
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)

    mode = "seed" if args.seed else "update"
    if args.apply and import_service.confirm_required(mode) and args.confirm != args.target:
        raise SystemExit(f"A seed here needs --confirm {args.target}")
    if not args.file.is_file():
        raise SystemExit(f"No such file: {args.file}")

    redis_mgr.initialize()
    try:
        report = asyncio.run(
            import_service.run_locked(
                args.file.read_bytes(),
                args.target,
                mode,
                apply=args.apply,
                actor=ACTOR,
                ref="cli",
                sheets=dict(args.sheet) or None,
            )
        )
    except DomainException as exc:
        raise SystemExit(str(exc.detail)) from exc
    text = json.dumps(report, indent=2, default=str) if args.json else describe(report)
    return text, 1 if report["errors"] else 0


if __name__ == "__main__":
    output, code = main()
    print(output)
    sys.exit(code)
