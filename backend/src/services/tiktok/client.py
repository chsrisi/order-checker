"""TikTok Shop Partner API client (IMPLEMENTATION_PLAN T18.4, P-273).

Ported from ``tools/marketplace-sandbox/tts_client.py``, whose behaviour the sandbox and the
read-only run against the real shop confirmed (``docs/MARKETPLACE_SANDBOX_FINDINGS.md``):

- Requests to the API host are signed (202309 signature, the documented example is a test).
- Token calls go to the auth host as GET with the app key and secret in the query, unsigned.
- Success is ``code`` 0 only: some errors arrive with HTTP 200 (F19).
- A rate-limited call (HTTP 429 or code 36009002) is retried after ``Retry-After``.
- Only five calls are allowed (P-273). The published app holds permissions that may allow more,
  so anything else is refused before it is sent.

The client holds no tokens: callers pass the access token (``tokens.TikTokTokens`` keeps it
fresh). Nothing secret is ever logged: no URL, no token, no secret.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional
from urllib.parse import urlencode

import aiohttp

from ...config import get_config_value

logger = logging.getLogger("backend.services.tiktok.client")

DEFAULT_API_URL = "https://open-api.tiktokglobalshop.com"
DEFAULT_AUTH_URL = "https://auth.tiktok-shops.com"
# Seller authorization link, Rest of World (Indonesia). A Development Shop is authorized from
# the link its own console generates instead (F16).
AUTHORIZE_URL = "https://services.tiktokshop.com/open/authorize"

TOKEN_GET = "/api/v2/token/get"
TOKEN_REFRESH = "/api/v2/token/refresh"
SHOPS = "/authorization/202309/shops"
ORDER_SEARCH = "/order/202309/orders/search"
ORDER_DETAIL = "/order/202309/orders"

# P-273: every call the server may make. Anything else is refused before it is sent.
ALLOWED_CALLS = frozenset(
    {
        ("GET", TOKEN_GET),
        ("GET", TOKEN_REFRESH),
        ("GET", SHOPS),
        ("POST", ORDER_SEARCH),
        ("GET", ORDER_DETAIL),
    }
)
AUTH_HOST_PATHS = frozenset({TOKEN_GET, TOKEN_REFRESH})

DETAIL_MAX_IDS = 50  # one call; 51 ids fail the whole call with 98001004 (F18)
SEARCH_MAX_PAGE_SIZE = 100
RATE_LIMITED = 36009002
MAX_ATTEMPTS = 3
MAX_RETRY_WAIT = 30.0
TIMEOUT_SECONDS = 30

# Never part of the signature (Sign your API request, step 2).
_UNSIGNED = frozenset({"sign", "access_token"})
_SECRET_PAIRS = re.compile(
    r"\b(access_token|refresh_token|app_secret|auth_code|code|sign)=[^&\s'\"]+", re.IGNORECASE
)


def redact(text: str) -> str:
    """Hide tokens and secrets in anything that may end up in a log or an error."""
    return _SECRET_PAIRS.sub(r"\1=<redacted>", text)


def sign(path: str, params: dict[str, Any], body: str, app_secret: str) -> str:
    """The 202309 request signature.

    1. Drop ``sign`` and ``access_token`` from the query parameters.
    2. Sort the rest by key and join them as ``key + value`` with no separators.
    3. Prepend the path; append the body exactly as sent, if there is one.
    4. Wrap the string in the app secret on both sides.
    5. HMAC-SHA256 with the app secret as the key, lowercase hex.
    """
    joined = "".join(f"{k}{params[k]}" for k in sorted(params) if k not in _UNSIGNED)
    base = f"{app_secret}{path}{joined}{body}{app_secret}"
    return hmac.new(app_secret.encode(), base.encode(), hashlib.sha256).hexdigest()


class TikTokError(Exception):
    """Any failed TikTok call. The message never holds a secret."""

    def __init__(
        self,
        message: str,
        *,
        status: Optional[int] = None,
        code: Optional[int] = None,
        request_id: Optional[str] = None,
    ):
        super().__init__(redact(message))
        self.status, self.code, self.request_id = status, code, request_id


class TikTokNotConfigured(TikTokError):
    """``TIKTOK_APP_KEY`` or ``TIKTOK_APP_SECRET`` is missing."""


class TikTokCallRefused(TikTokError):
    """A call outside the allow-list (P-273). Never sent."""


class TikTokApiError(TikTokError):
    """TikTok answered with an error envelope, or something that isn't one."""


@dataclass(frozen=True)
class TikTokConfig:
    app_key: str
    app_secret: str = field(repr=False)
    service_id: str = ""
    api_url: str = DEFAULT_API_URL
    auth_url: str = DEFAULT_AUTH_URL

    @classmethod
    def load(cls) -> TikTokConfig:
        app_key = get_config_value("TIKTOK_APP_KEY")
        app_secret = get_config_value("TIKTOK_APP_SECRET")
        if not (app_key and app_secret):
            raise TikTokNotConfigured("TIKTOK_APP_KEY and TIKTOK_APP_SECRET must be configured")
        return cls(
            app_key=app_key,
            app_secret=app_secret,
            service_id=get_config_value("TIKTOK_SERVICE_ID") or "",
            api_url=(get_config_value("TIKTOK_API_URL") or DEFAULT_API_URL).rstrip("/"),
            auth_url=(get_config_value("TIKTOK_AUTH_URL") or DEFAULT_AUTH_URL).rstrip("/"),
        )


def authorize_link(service_id: str, state: str) -> str:
    """The seller authorization link. The redirect carries ``code`` and our ``state``."""
    return f"{AUTHORIZE_URL}?{urlencode({'service_id': service_id, 'state': state})}"


def _retry_wait(retry_after: Optional[str], attempt: int) -> float:
    try:
        wait = float(retry_after) if retry_after else 0.0
    except ValueError:
        wait = 0.0
    return min(MAX_RETRY_WAIT, wait if wait > 0 else 2.0**attempt)


class TikTokClient:
    def __init__(
        self,
        session: aiohttp.ClientSession,
        config: TikTokConfig,
        *,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    ):
        self.session, self.config = session, config
        self._clock, self._sleep = clock, sleep

    # --- auth host -------------------------------------------------------------------------

    async def token_get(self, auth_code: str) -> dict[str, Any]:
        """Authorization code (single use, 30 minutes) → the first token pair."""
        return await self._request(
            "GET", TOKEN_GET, query={"auth_code": auth_code, "grant_type": "authorized_code"}
        )

    async def token_refresh(self, refresh_token: str) -> dict[str, Any]:
        """A new pair. Both tokens rotate; the old ones keep working (F17)."""
        return await self._request(
            "GET",
            TOKEN_REFRESH,
            query={"refresh_token": refresh_token, "grant_type": "refresh_token"},
        )

    # --- API host --------------------------------------------------------------------------

    async def get_shops(self, access_token: str) -> list[dict[str, Any]]:
        data = await self._request("GET", SHOPS, access_token=access_token)
        return list(data.get("shops") or [])

    async def search_orders(
        self,
        access_token: str,
        shop_cipher: str,
        filters: dict[str, Any],
        *,
        page_size: int = SEARCH_MAX_PAGE_SIZE,
        page_token: str = "",
        sort_field: str = "update_time",
    ) -> dict[str, Any]:
        """One page: ``orders``, ``next_page_token``, ``total_count``."""
        query: dict[str, Any] = {
            "page_size": max(1, min(page_size, SEARCH_MAX_PAGE_SIZE)),
            "sort_field": sort_field,
        }
        if page_token:
            query["page_token"] = page_token
        return await self._request(
            "POST",
            ORDER_SEARCH,
            access_token=access_token,
            shop_cipher=shop_cipher,
            query=query,
            body=filters,
        )

    async def get_orders(
        self, access_token: str, shop_cipher: str, ids: list[str]
    ) -> list[dict[str, Any]]:
        """Up to 50 orders by id. Unknown ids come back as id-less stubs with ``code`` 0
        (F18): only orders whose ``id`` was asked for are returned, so a stub is "not found"."""
        if not ids:
            return []
        if len(ids) > DETAIL_MAX_IDS:
            raise ValueError(f"at most {DETAIL_MAX_IDS} order ids per call")
        if not all(i.isdigit() for i in ids):
            raise ValueError("TikTok order ids are digits only")
        data = await self._request(
            "GET",
            ORDER_DETAIL,
            access_token=access_token,
            shop_cipher=shop_cipher,
            query={"ids": ",".join(ids)},
        )
        asked = set(ids)
        return [o for o in data.get("orders") or [] if str(o.get("id") or "") in asked]

    # --- transport -------------------------------------------------------------------------

    async def _request(
        self,
        method: str,
        path: str,
        *,
        access_token: str = "",
        shop_cipher: str = "",
        query: Optional[dict[str, Any]] = None,
        body: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        if (method, path) not in ALLOWED_CALLS:
            logger.error(
                "tiktok_call_refused",
                extra={"event": "tiktok.call.refused", "method": method, "path": path},
            )
            raise TikTokCallRefused(f"{method} {path} is not an allowed TikTok call")
        raw_body = json.dumps(body, separators=(",", ":")) if body is not None else ""
        for attempt in range(1, MAX_ATTEMPTS + 1):
            url, headers = self._prepare(path, access_token, shop_cipher, query or {}, raw_body)
            status, retry_after, envelope = await self._send(method, path, url, raw_body, headers)
            code = envelope.get("code")
            if status == 200 and code == 0:
                data = envelope.get("data")
                return data if isinstance(data, dict) else {}
            if (status == 429 or code == RATE_LIMITED) and attempt < MAX_ATTEMPTS:
                wait = _retry_wait(retry_after, attempt)
                logger.warning(
                    "tiktok_rate_limited",
                    extra={"event": "tiktok.call.rate_limited", "path": path, "wait": wait},
                )
                await self._sleep(wait)
                continue
            break
        request_id = envelope.get("request_id")
        logger.warning(
            "tiktok_call_failed",
            extra={
                "event": "tiktok.call.failed",
                "path": path,
                "status": status,
                "code": code,
                "request_id": request_id,
            },
        )
        raise TikTokApiError(
            f"TikTok {path}: HTTP {status}, code {code}: {envelope.get('message')}",
            status=status,
            code=code if isinstance(code, int) else None,
            request_id=request_id if isinstance(request_id, str) else None,
        )

    def _prepare(
        self,
        path: str,
        access_token: str,
        shop_cipher: str,
        params: dict[str, Any],
        raw_body: str,
    ) -> tuple[str, dict[str, str]]:
        cfg = self.config
        if path in AUTH_HOST_PATHS:
            query = {"app_key": cfg.app_key, "app_secret": cfg.app_secret, **params}
            return f"{cfg.auth_url}{path}?{urlencode(query)}", {}
        if not access_token:
            raise TikTokError("no TikTok access token: connect the shop first")
        query = {"app_key": cfg.app_key, "timestamp": int(self._clock())}
        if shop_cipher:
            query["shop_cipher"] = shop_cipher
        query.update(params)
        query["sign"] = sign(path, query, raw_body, cfg.app_secret)
        headers = {"Content-Type": "application/json", "x-tts-access-token": access_token}
        return f"{cfg.api_url}{path}?{urlencode(query)}", headers

    async def _send(
        self, method: str, path: str, url: str, raw_body: str, headers: dict[str, str]
    ) -> tuple[int, Optional[str], dict[str, Any]]:
        try:
            async with self.session.request(
                method,
                url,
                data=raw_body.encode() if raw_body else None,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=TIMEOUT_SECONDS),
            ) as resp:
                status, raw = resp.status, await resp.read()
                retry_after = resp.headers.get("Retry-After")
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            # The exception text may hold the URL, which may hold the app secret: never log it.
            logger.warning(
                "tiktok_unreachable",
                extra={
                    "event": "tiktok.call.unreachable",
                    "path": path,
                    "error": type(exc).__name__,
                },
            )
            raise TikTokError(f"TikTok could not be reached ({type(exc).__name__})") from None
        try:
            envelope = json.loads(raw or b"{}")
        except ValueError:
            envelope = {}
        return status, retry_after, envelope if isinstance(envelope, dict) else {}
