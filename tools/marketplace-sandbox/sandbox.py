"""TikTok Shop / Tokopedia sandbox probe (docs/archive/MARKETPLACE_SANDBOX_SPEC.md).

Each command mirrors one Shopee call the backend makes (spec §3), saves the full response
under ``out/`` (git-ignored: it holds buyer data) and appends one redacted line per call to
``out/calls.jsonl`` (status, time, request id) for the findings.

    python sandbox.py auth-link
    python sandbox.py token-get --auth-code CODE [--write-env]
    python sandbox.py token-refresh [--write-env]
    python sandbox.py shops
    python sandbox.py orders-search [--status AWAITING_SHIPMENT] [--days 2] [--page-size 50] [--by update]
    python sandbox.py order-detail (--ids A,B | --from-file out/....json)
    python sandbox.py package PACKAGE_ID
    python sandbox.py ship PACKAGE_ID [--handover PICKUP|DROP_OFF]      (Development Shop only)
    python sandbox.py label PACKAGE_ID [--type SHIPPING_LABEL] [--size A6] [--download]
                                                                        (Development Shop only)
    python sandbox.py raw METHOD PATH [--query k=v ...] [--body JSON] [--no-shop]
    python sandbox.py compat FILE [--json]

Error responses are saved too (``<cmd>-error``). To record the error codes for a broken
request (spec §5.1), put ``--bad-sign`` or ``--ts-offset SECONDS`` before the command.
"""

from __future__ import annotations

import argparse
import json
import secrets
import sys
import time
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import compat
from tts_client import ApiError, Client, Config, Result, authorize_link, redact

HERE = Path(__file__).resolve().parent
ENV_FILE = HERE / ".env"
OUT = HERE / "out"

# Paths from the endpoint reference pages (docs/external/tiktok-shop/).
PATH_SHOPS = "/authorization/202309/shops"
PATH_SEARCH = "/order/202309/orders/search"  # POST; page_size 1-100
PATH_DETAIL = "/order/202309/orders"  # GET; ids 1-50, one bad id fails the whole call
PATH_PACKAGE = "/fulfillment/202309/packages/{package_id}"
PATH_LABEL = (
    "/fulfillment/202309/packages/{package_id}/shipping_documents"  # GET; doc_url lives 24 h
)
PATH_SHIP = "/fulfillment/202309/packages/ship"  # POST; Batch Ship Packages: books the courier
DETAIL_CHUNK = 50


def save(name: str, result: Result) -> Path:
    OUT.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = OUT / f"{stamp}-{name}.json"
    n = 1
    while path.exists():  # two calls in one second must not overwrite each other
        n += 1
        path = OUT / f"{stamp}-{name}-{n}.json"
    path.write_text(json.dumps(result.envelope, indent=2, ensure_ascii=False))
    with (OUT / "calls.jsonl").open("a") as log:
        log.write(
            json.dumps(
                {
                    "at": stamp,
                    "cmd": name,
                    "method": result.method,
                    "path": result.path,
                    "status": result.status,
                    "ms": result.elapsed_ms,
                    "code": result.envelope.get("code"),
                    "message": result.envelope.get("message"),
                    "request_id": result.envelope.get("request_id"),
                    "retry_after": result.retry_after,
                }
            )
            + "\n"
        )
    print(
        f"{result.method} {result.path} → {result.status} in {result.elapsed_ms} ms, saved {path.relative_to(HERE)}"
    )
    return path


class NotDevShop(SystemExit):
    """A command that writes (or fetches a label) was pointed at a shop that isn't the
    Development Shop. There is no sandbox host for TikTok (F16): the cipher is the only guard."""


def require_dev_shop(config: Config, what: str) -> None:
    """Refuse unless TTS_DEV_SHOP_CIPHER is set and is the shop the call goes to."""
    if not config.dev_shop_cipher:
        raise NotDevShop(
            f"{what} refused: TTS_DEV_SHOP_CIPHER is empty. Set it by hand to the Development "
            "Shop's cipher (from `shops`, run with the Development Shop's token)."
        )
    if config.shop_cipher != config.dev_shop_cipher:
        raise NotDevShop(
            f"{what} refused: TTS_SHOP_CIPHER is not the Development Shop's. Never ship or fetch "
            "labels on a real shop."
        )


def cmd_ship(client: Client, args: argparse.Namespace) -> None:
    """Batch Ship Packages for one package: ready to ship → processed (books the courier)."""
    package: dict[str, Any] = {"id": args.package_id}
    if args.handover:
        package["handover_method"] = args.handover
    result = client.call("POST", PATH_SHIP, body={"packages": [package]})
    save("ship", result)
    errors = (result.data or {}).get("errors") or []
    for err in errors:  # code 0 can still hold per-package failures
        print(f"  package error {err.get('code')}: {err.get('message')}")
    if not errors:
        print(
            "  shipped; read it again with `package` and `order-detail` (status, tracking number)"
        )


def document_request(url: str) -> urllib.request.Request:
    """The request for a shipping document's ``doc_url``. It comes from an API answer, so only an
    https URL with a host is fetched: urllib would also open ``file://`` and others."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise SystemExit(f"refused: doc_url is not an https URL ({parts.scheme or 'no'} scheme)")
    return urllib.request.Request(url, method="GET")


def download(url: str, name: str) -> Path:
    """Save a shipping document. The URL is the marketplace's, valid 24 h; no auth needed."""
    req = document_request(url)
    OUT.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected -- document_request lets only https URLs with a host through (no file://), tested
    with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 (https only, checked above)
        body = resp.read()
        kind = resp.headers.get("Content-Type", "") if resp.headers else ""
    ext = ".png" if "png" in kind else ".pdf"
    path = OUT / f"{stamp}-{name}{ext}"
    path.write_bytes(body)
    print(f"  saved {path.relative_to(HERE)} ({len(body)} bytes, {kind or 'no content type'})")
    return path


def write_env(updates: dict[str, str]) -> None:
    """Replace or append keys in the tool's own .env. Values are never printed."""
    lines = ENV_FILE.read_text().splitlines() if ENV_FILE.exists() else []
    done = set()
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if key in updates:
            lines[i] = f"{key}={updates[key]}"
            done.add(key)
    lines += [f"{k}={v}" for k, v in updates.items() if k not in done]
    ENV_FILE.write_text("\n".join(lines) + "\n")
    print(f"Wrote {', '.join(updates)} to {ENV_FILE.name}")


def token_summary(result: Result, write: bool, now: float | None = None) -> None:
    """Print what a token response says, never the tokens. ``*_expire_in`` are Unix timestamps."""
    data = result.data or {}
    now = time.time() if now is None else now
    for key in ("access_token_expire_in", "refresh_token_expire_in"):
        value = data.get(key)
        if isinstance(value, int):
            at = datetime.fromtimestamp(value, UTC).isoformat()
            print(f"  {key}: {at} ({(value - now) / 86400:.1f} days left)")
    for key in ("seller_base_region", "user_type", "open_id", "granted_scopes"):
        if key in data:
            print(f"  {key}: {data[key]}")
    if data.get("user_type") not in (None, 0):
        print("  user_type is not 0 (seller): check the authorization link matches the app type")
    if write and data.get("access_token"):
        write_env(
            {
                "TTS_ACCESS_TOKEN": data["access_token"],
                "TTS_REFRESH_TOKEN": data.get("refresh_token", ""),
            }
        )
    elif data.get("access_token"):
        print("  Tokens are in the saved response; pass --write-env to store them in .env")


def cmd_orders_search(client: Client, args: argparse.Namespace) -> None:
    """Mirrors fetch_sns_for_status: one status, a create-time window, paged."""
    now = int(time.time())
    field = (
        f"{args.by}_time"  # create (our Shopee sync) or update (incremental sync, a TikTok option)
    )
    body: dict[str, Any] = {f"{field}_ge": now - args.days * 86400, f"{field}_lt": now}
    if args.status:
        body["order_status"] = args.status
    token, page, ids = "", 0, []
    while True:
        params: dict[str, Any] = {"page_size": args.page_size, "sort_field": field}
        if token:
            params["page_token"] = token
        result = client.call("POST", PATH_SEARCH, params=params, body=body)
        save(f"orders-search-p{page}", result)
        data = result.data or {}
        orders = data.get("orders") or []
        warn_unknowns(orders)
        ids += [str(o.get("id")) for o in orders]
        token = data.get("next_page_token") or ""
        page += 1
        if not token or not orders or page >= args.max_pages:
            break
    print(f"{len(ids)} orders over {page} page(s); total_count={data.get('total_count')}")
    if ids:
        print("ids: " + ",".join(ids[:20]) + (" …" if len(ids) > 20 else ""))


def cmd_order_detail(client: Client, args: argparse.Namespace) -> None:
    """Mirrors fetch_chunk_details: ids in chunks."""
    if args.from_file:
        ids = [
            str(o["id"]) for o in compat.orders_from(json.loads(Path(args.from_file).read_text()))
        ]
    else:
        ids = [i.strip() for i in (args.ids or "").split(",") if i.strip()]
    if not ids:
        raise SystemExit("No order ids")
    for n in range(0, len(ids), DETAIL_CHUNK):
        chunk = ids[n : n + DETAIL_CHUNK]
        result = client.call("GET", PATH_DETAIL, params={"ids": ",".join(chunk)})
        save(f"order-detail-{n // DETAIL_CHUNK}", result)
        warn_unknowns((result.data or {}).get("orders") or [])


def warn_unknowns(orders: list[dict[str, Any]]) -> None:
    """Loud, on stderr: cases no real call has confirmed (Tokopedia above all). Ids masked."""
    for order in orders:
        for f in compat.unknowns(order):
            tail = str(order.get("id") or "")[-4:]
            print(f"!!! UNKNOWN order …{tail}: {f.code}: {f.text}", file=sys.stderr)


def cmd_compat(args: argparse.Namespace) -> None:
    orders = compat.orders_from(json.loads(Path(args.file).read_text()))
    warn_unknowns(orders)
    rep = compat.report(orders)
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return
    print(f"{rep['orders']} order(s)")
    for f in rep["findings"]:
        print(f"  [{f['level']}] {f['code']} × {f['count']}")
    print("TikTok order keys we don't read: " + ", ".join(rep["unread_order_keys"]))


def cmd_auth_link(config: Config) -> None:
    if not config.service_id:
        raise SystemExit("TTS_SERVICE_ID is empty: copy it from the app page in Partner Center")
    print(authorize_link(config.service_id, secrets.token_urlsafe(16)))
    print(
        "Open it, approve, and copy `code` from the redirect URL: it expires in 30 min, single use."
    )
    print("Then: python sandbox.py token-get --auth-code CODE --write-env")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--bad-sign", action="store_true", help="send a wrong signature (record the error code)"
    )
    p.add_argument(
        "--ts-offset", type=int, default=0, help="shift the timestamp by SECONDS (e.g. -600)"
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("auth-link")
    s = sub.add_parser("token-get")
    s.add_argument("--auth-code", required=True)
    s.add_argument("--write-env", action="store_true")
    s = sub.add_parser("token-refresh")
    s.add_argument("--write-env", action="store_true")
    sub.add_parser("shops")
    s = sub.add_parser("orders-search")
    s.add_argument("--status")
    s.add_argument("--days", type=int, default=2)
    s.add_argument("--page-size", type=int, default=50)
    s.add_argument("--max-pages", type=int, default=20)
    s.add_argument("--by", choices=("create", "update"), default="create", help="time window field")
    s = sub.add_parser("order-detail")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--ids")
    g.add_argument("--from-file")
    s = sub.add_parser("package")
    s.add_argument("package_id")
    s = sub.add_parser("ship")
    s.add_argument("package_id")
    s.add_argument("--handover", choices=("PICKUP", "DROP_OFF"))
    s = sub.add_parser("label")
    s.add_argument("package_id")
    s.add_argument("--type", default="SHIPPING_LABEL")
    s.add_argument("--size", choices=("A6", "A5"))
    s.add_argument("--download", action="store_true", help="save the document to out/")
    s = sub.add_parser("raw")
    s.add_argument("method")
    s.add_argument("path")
    s.add_argument("--query", nargs="*", default=[])
    s.add_argument("--body")
    s.add_argument("--no-shop", action="store_true")
    s = sub.add_parser("compat")
    s.add_argument("file")
    s.add_argument("--json", action="store_true")
    args = p.parse_args(argv)

    if args.cmd == "compat":
        cmd_compat(args)
        return 0

    config = Config.from_env(ENV_FILE)
    if args.cmd == "auth-link":
        cmd_auth_link(config)
        return 0

    if args.cmd in ("ship", "label"):
        require_dev_shop(config, args.cmd)
    if args.cmd == "raw" and args.method.upper() != "GET":
        require_dev_shop(config, f"raw {args.method.upper()}")

    client = Client(config, bad_sign=args.bad_sign, ts_offset=args.ts_offset)
    try:
        if args.cmd == "token-get":
            r = client.token_get(args.auth_code)
            save("token-get", r)
            token_summary(r, args.write_env)
        elif args.cmd == "token-refresh":
            r = client.token_refresh()
            save("token-refresh", r)
            token_summary(r, args.write_env)
        elif args.cmd == "shops":
            r = client.call("GET", PATH_SHOPS, shop_scoped=False)
            save("shops", r)
            for shop in (r.data or {}).get("shops", []):
                print(
                    f"  {shop.get('name')} · region {shop.get('region')} · id {shop.get('id')} · cipher {shop.get('cipher')}"
                )
        elif args.cmd == "orders-search":
            cmd_orders_search(client, args)
        elif args.cmd == "order-detail":
            cmd_order_detail(client, args)
        elif args.cmd == "package":
            save("package", client.call("GET", PATH_PACKAGE.format(package_id=args.package_id)))
        elif args.cmd == "ship":
            cmd_ship(client, args)
        elif args.cmd == "label":
            params = {"document_type": args.type}
            if args.size:
                params["document_size"] = args.size
            r = client.call("GET", PATH_LABEL.format(package_id=args.package_id), params=params)
            save("label", r)
            data = r.data or {}
            print(f"  tracking_number present: {bool(data.get('tracking_number'))}")
            if args.download and data.get("doc_url"):
                download(data["doc_url"], f"label-{args.package_id[-4:]}")
            elif data.get("doc_url"):
                print("  doc_url in the saved file (valid 24 h); --download saves the document")
        elif args.cmd == "raw":
            query = dict(kv.split("=", 1) for kv in args.query)
            body = json.loads(args.body) if args.body else None
            save(
                "raw",
                client.call(
                    args.method.upper(),
                    args.path,
                    params=query,
                    body=body,
                    shop_scoped=not args.no_shop,
                ),
            )
    except ApiError as e:
        save(f"{args.cmd}-error", e.result)
        print(redact(str(e)), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
