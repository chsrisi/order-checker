"""Minimal TikTok Shop Partner API client for sandbox testing (MARKETPLACE_SANDBOX_SPEC).

Standard library only: this is a throwaway test harness, not backend code, and adds no
dependency. Everything marked VERIFY comes from community SDKs and memory, not from the
official Partner Center docs; the sandbox session confirms or corrects it (spec §4).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Both can be overridden in the tool's .env. The sandbox app uses the same API host
# (Methods and endpoints: "Domains and environments").
DEFAULT_API_BASE = "https://open-api.tiktokglobalshop.com"
# Confirmed by the Authorization overview (all markets).
DEFAULT_AUTH_BASE = "https://auth.tiktok-shops.com"
# Seller authorization link, Rest of World (Indonesia); the US uses services.us.tiktokshop.com.
AUTHORIZE_URL = "https://services.tiktokshop.com/open/authorize"

# Never part of the signature (Sign your API request, step 2).
_UNSIGNED = {"sign", "access_token"}

_SECRET_KEYS = re.compile(
    r"\b(access_token|refresh_token|app_secret|auth_code|sign)=[^&\s'\"]+", re.IGNORECASE
)


def redact(text: str) -> str:
    """Hide tokens and secrets in anything printed or saved as a log line."""
    return _SECRET_KEYS.sub(r"\1=<redacted>", text)


def sign(path: str, params: dict[str, Any], body: str, app_secret: str) -> str:
    """The 202309 request signature (Sign your API request; the doc's worked example is a test).

    1. Drop ``sign`` and ``access_token`` from the query parameters.
    2. Sort the rest by key and join them as ``key + value`` with no separators.
    3. Prepend the path; append the body exactly as sent, if there is one (not for multipart).
    4. Wrap the string in the app secret on both sides.
    5. HMAC-SHA256 with the app secret as the key, lowercase hex.
    """
    joined = "".join(f"{k}{params[k]}" for k in sorted(params) if k not in _UNSIGNED)
    base = f"{app_secret}{path}{joined}{body}{app_secret}"
    return hmac.new(app_secret.encode(), base.encode(), hashlib.sha256).hexdigest()


def load_env(path: Path) -> dict[str, str]:
    """Read ``KEY=value`` lines from the tool's own .env (never the backend's)."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


@dataclass
class Config:
    app_key: str
    app_secret: str
    api_base: str = DEFAULT_API_BASE
    auth_base: str = DEFAULT_AUTH_BASE
    access_token: str = ""
    refresh_token: str = ""
    shop_cipher: str = ""
    service_id: str = ""
    # The Development Shop's cipher, set by hand: the only thing that tells it from a real shop
    # (same API host, F16). Commands that write or fetch labels refuse any other shop.
    dev_shop_cipher: str = ""

    @classmethod
    def from_env(cls, env_file: Path) -> Config:
        values = {
            **load_env(env_file),
            **{k: v for k, v in os.environ.items() if k.startswith("TTS_")},
        }
        missing = [k for k in ("TTS_APP_KEY", "TTS_APP_SECRET") if not values.get(k)]
        if missing:
            raise SystemExit(
                f"Missing in {env_file.name}: {', '.join(missing)} (copy .env.example)"
            )
        return cls(
            app_key=values["TTS_APP_KEY"],
            app_secret=values["TTS_APP_SECRET"],
            api_base=values.get("TTS_API_BASE") or DEFAULT_API_BASE,
            auth_base=values.get("TTS_AUTH_BASE") or DEFAULT_AUTH_BASE,
            access_token=values.get("TTS_ACCESS_TOKEN", ""),
            refresh_token=values.get("TTS_REFRESH_TOKEN", ""),
            shop_cipher=values.get("TTS_SHOP_CIPHER", ""),
            service_id=values.get("TTS_SERVICE_ID", ""),
            dev_shop_cipher=values.get("TTS_DEV_SHOP_CIPHER", ""),
        )


@dataclass
class Result:
    """One call: what was sent (secrets redacted) and the decoded envelope."""

    method: str
    path: str
    url: str
    status: int
    elapsed_ms: int
    envelope: dict[str, Any]
    # Rate limiting: HTTP 429 / code 36009002 may carry Retry-After (Common errors).
    retry_after: str | None = None

    @property
    def data(self) -> Any:
        return self.envelope.get("data")


class ApiError(RuntimeError):
    """A failed call. ``result`` keeps the full error envelope so it can be saved for findings."""

    def __init__(self, result: Result):
        env = result.envelope
        super().__init__(
            f"HTTP {result.status}, code {env.get('code')}: {env.get('message')} "
            f"(request_id {env.get('request_id')})"
        )
        self.result = result
        self.status, self.code, self.request_id = (
            result.status,
            env.get("code"),
            env.get("request_id"),
        )


def authorize_link(service_id: str, state: str) -> str:
    """The seller authorization link (Authorization overview, ROW). The redirect carries ``code``."""
    return f"{AUTHORIZE_URL}?{urllib.parse.urlencode({'service_id': service_id, 'state': state})}"


class Client:
    def __init__(
        self, config: Config, timeout: float = 20.0, bad_sign: bool = False, ts_offset: int = 0
    ):
        self.config = config
        self.timeout = timeout
        # Deliberately broken requests, to record the error codes (spec §5.1).
        self.bad_sign = bad_sign
        self.ts_offset = ts_offset

    # --- auth host: GET, app_key + app_secret in the query, no signature (Authorization overview) ---

    def token_get(self, auth_code: str) -> Result:
        """Auth code → first token pair. Shopee has no equivalent call in our code (set up by hand)."""
        return self._auth(
            "/api/v2/token/get",
            {"auth_code": auth_code, "grant_type": "authorized_code"},
        )

    def token_refresh(self) -> Result:
        """Mirrors Shopee ``/api/v2/auth/access_token/get`` (refresh)."""
        if not self.config.refresh_token:
            raise SystemExit("TTS_REFRESH_TOKEN is empty: run token-get first")
        return self._auth(
            "/api/v2/token/refresh",
            {"refresh_token": self.config.refresh_token, "grant_type": "refresh_token"},
        )

    def _auth(self, path: str, params: dict[str, Any]) -> Result:
        query = {"app_key": self.config.app_key, "app_secret": self.config.app_secret, **params}
        url = f"{self.config.auth_base}{path}?{urllib.parse.urlencode(query)}"
        return self._send("GET", path, url, None, {})

    # --- API host: signed ------------------------------------------------------------------

    def call(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        shop_scoped: bool = True,
    ) -> Result:
        if not self.config.access_token:
            raise SystemExit("TTS_ACCESS_TOKEN is empty: run token-get or token-refresh first")
        query: dict[str, Any] = {
            "app_key": self.config.app_key,
            "timestamp": int(time.time()) + self.ts_offset,
        }
        if shop_scoped:
            if not self.config.shop_cipher:
                raise SystemExit("TTS_SHOP_CIPHER is empty: run `shops` and copy the cipher")
            query["shop_cipher"] = self.config.shop_cipher
        query.update(params or {})
        raw_body = json.dumps(body, separators=(",", ":")) if body is not None else ""
        query["sign"] = sign(path, query, raw_body, self.config.app_secret)
        if self.bad_sign:
            query["sign"] = query["sign"][::-1]
        url = f"{self.config.api_base}{path}?{urllib.parse.urlencode(query)}"
        headers = {
            "Content-Type": "application/json",
            "x-tts-access-token": self.config.access_token,  # header: Authorization overview
        }
        return self._send(method, path, url, raw_body or None, headers)

    def _send(
        self, method: str, path: str, url: str, body: str | None, headers: dict[str, str]
    ) -> Result:
        req = urllib.request.Request(
            url, data=body.encode() if body else None, method=method, headers=headers
        )
        started = time.monotonic()
        try:
            # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected -- local sandbox harness; the URL is the TikTok Shop API base from its own config
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                status, raw, resp_headers = resp.status, resp.read(), resp.headers
        except urllib.error.HTTPError as e:
            status, raw, resp_headers = e.code, e.read(), e.headers
        elapsed = int((time.monotonic() - started) * 1000)
        try:
            envelope = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            envelope = {"code": None, "message": raw[:500].decode(errors="replace")}
        retry_after = resp_headers.get("Retry-After") if resp_headers else None
        result = Result(method, path, redact(url), status, elapsed, envelope, retry_after)
        # code 0 = success; errors also come with HTTP 401/403/404/408/429/5xx (Common errors).
        # 36009004 covers several failures: branch on the message, never on the code alone.
        if status != 200 or envelope.get("code") not in (0, None):
            raise ApiError(result)
        return result
