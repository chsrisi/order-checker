# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "python-dotenv>=1.0.0",
#     "requests>=2.31.0",
# ]
# ///
"""Shopee OAuth token exchange helper.

Exchanges a temporary authorization code (obtained after shop owner authorizes the app)
for the initial shop-level `access_token` and `refresh_token` via Shopee OpenAPI v2.

Prerequisites:
  - PARTNER_ID, PARTNER_KEY, and SHOP_ID set in backend/.env (or passed via CLI).

Usage:
  # Using code from command line:
  uv run backend/temp/shopee_get_token.py <AUTH_CODE>

  # Or with custom parameters:
  uv run backend/temp/shopee_get_token.py <AUTH_CODE> --partner-id 12345 --partner-key KEY --shop-id 67890
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import sys
import time
from pathlib import Path

import dotenv
import requests

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from src.config import get_config_int, get_config_value


def get_token_shop_level(
    code: str,
    partner_id: int,
    partner_key: str,
    shop_id: int,
    host: str = "https://partner.shopeemobile.com",
) -> tuple[str | None, str | None, dict]:
    timest = int(time.time())
    path = "/api/v2/auth/token/get"
    body = {"code": code, "shop_id": shop_id, "partner_id": partner_id}
    base_string = f"{partner_id}{path}{timest}".encode()
    sign = hmac.new(partner_key.encode(), base_string, hashlib.sha256).hexdigest()
    url = f"{host}{path}?partner_id={partner_id}&timestamp={timest}&sign={sign}"

    headers = {"Content-Type": "application/json"}
    resp = requests.post(url, json=body, headers=headers, timeout=30)
    ret = resp.json()

    access_token = ret.get("access_token")
    refresh_token = ret.get("refresh_token")
    return access_token, refresh_token, ret


def main() -> None:
    partner_id_default = get_config_int("PARTNER_ID", 0) or None
    partner_key_default = get_config_value("PARTNER_KEY")
    shop_id_default = get_config_int("SHOP_ID", 0) or None
    host_default = get_config_value("SHOPEE_URL", "https://partner.shopeemobile.com")

    parser = argparse.ArgumentParser(description="Exchange Shopee auth code for initial tokens.")
    parser.add_argument("code", help="Shopee OAuth authorization code from redirect callback")
    parser.add_argument("--partner-id", type=int, default=partner_id_default, help="Shopee Partner ID")
    parser.add_argument("--partner-key", default=partner_key_default, help="Shopee Partner Key")
    parser.add_argument("--shop-id", type=int, default=shop_id_default, help="Shopee Shop ID")
    parser.add_argument(
        "--host",
        default=host_default,
        help="Shopee API base host",
    )
    args = parser.parse_args()

    if not args.partner_id or not args.partner_key or not args.shop_id:
        sys.exit(
            "Error: PARTNER_ID, PARTNER_KEY, and SHOP_ID must be configured via src.config (.secrets/.env) or passed via flags."
        )

    print(f"Exchanging code for shop_id={args.shop_id}...")
    access_token, refresh_token, payload = get_token_shop_level(
        code=args.code,
        partner_id=int(args.partner_id),
        partner_key=args.partner_key,
        shop_id=int(args.shop_id),
        host=args.host,
    )

    if access_token and refresh_token:
        print("\nSuccessfully retrieved tokens:")
        print(f"ACCESS_TOKEN  = {access_token}")
        print(f"REFRESH_TOKEN = {refresh_token}")
        print("\nSave these to backend/.env or your secrets manager.")
    else:
        print("\nFailed to exchange code:")
        print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
