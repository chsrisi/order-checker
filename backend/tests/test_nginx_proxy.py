"""The admin image's nginx must proxy every backend path the console calls (same origin).

A path missing from the proxy regex falls through to the Flutter admin's ``index.html`` (HTTP 200,
HTML), which the console cannot tell from a failure: v0.11.0 shipped without ``/v2/layout``
proxied, so the Finder tray's map never showed.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "frontend" / "admin" / "nginx.conf.template"
CONSOLE_SRC = ROOT / "frontend" / "admin-web" / "src"


def _proxied_prefixes() -> set[str]:
    text = TEMPLATE.read_text(encoding="utf-8")
    match = re.search(r"location ~ \^/\(([^)]*)\)\(/\|\$\) \{\s*proxy_pass", text)
    assert match, "API proxy location not found in nginx.conf.template"
    return {p.replace("\\", "") for p in match.group(1).split("|")}


def test_v2_is_proxied_to_the_backend():
    assert "v2" in _proxied_prefixes()


def test_every_literal_api_path_the_console_calls_is_proxied():
    prefixes = _proxied_prefixes()
    calls = re.compile(
        r"""(?:\.(?:get|post|put|patch|delete|send)(?:<[^>]*>)?\(\s*(?:'[A-Z]+',\s*)?)['"`]/([a-z0-9.-]+)"""
    )
    missing: set[str] = set()
    for path in CONSOLE_SRC.rglob("*"):
        if (
            path.suffix not in {".ts", ".vue"}
            or ".test." in path.name
            or path.name == "schema.d.ts"
        ):
            continue
        for first in calls.findall(path.read_text(encoding="utf-8")):
            if first not in prefixes:
                missing.add(first)
    assert not missing, f"console calls paths nginx does not proxy: {sorted(missing)}"


def test_the_vite_dev_proxy_forwards_the_same_paths_as_nginx():
    """`npm run dev` proxies the API like the image's nginx; it also lacked `/v2` (2026-12-07)."""
    vite = (ROOT / "frontend" / "admin-web" / "vite.config.ts").read_text(encoding="utf-8")
    match = re.search(r"const apiPaths = \[([^\]]*)\]", vite)
    assert match, "apiPaths not found in vite.config.ts"
    dev = {p.strip().strip("'\"").lstrip("/") for p in match.group(1).split(",") if p.strip()}
    assert dev == _proxied_prefixes()
