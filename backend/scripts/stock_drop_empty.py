"""Remove the stock rows that hold nothing and say nothing (T13.1, V2_STOCK_DELTA MQ17).

    docker compose -f compose.yaml -f compose.prod.yaml exec server \\
        python -m scripts.stock_drop_empty --confirm

A row is removed only when its quantity is exactly 0 **and** it has no location (NULL or
blank): most are leftovers of the first import, and the apps show them as "no location".
Negative rows and rows with a location are never touched; the dry run reports them. Each
removal writes a ``drop_empty`` row to the stock log. Without --confirm nothing changes.
"""

import argparse
import sys

from src.services.queries.engine import get_db
from src.services.queries.stocks import drop_empty_rows, empty_row_census

ACTOR = "script:stock_drop_empty"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--confirm", action="store_true", help="remove the rows")
    args = parser.parse_args(argv)
    with get_db() as db:
        census = empty_row_census(db)
        print(
            f"{census['empty']} empty row(s) (0, no location) to remove; kept: "
            f"{census['negative_without_location']} negative without a location, "
            f"{census['zero_with_location']} at 0 with a location"
        )
        if not args.confirm:
            if census["empty"]:
                print("re-run with --confirm to remove them")
            return 0
        removed = drop_empty_rows(db, ACTOR)
        db.commit()
    print(f"removed {len(removed)} row(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
