"""The admin image's nginx must proxy every backend path the console calls (same origin), and
nothing the console serves as a page.

A path missing from the proxy regex falls through to ``index.html`` (HTTP 200, HTML), which the
console cannot tell from a failure: v0.11.0 shipped without ``/v2/layout`` proxied, so the
Finder tray's map never showed. Since the console moved to ``/`` (T21.2), a page whose path
starts with a proxied prefix would go to the backend instead.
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


def _console_page_paths() -> set[str]:
    nav = (CONSOLE_SRC / "nav.ts").read_text(encoding="utf-8")
    router = (CONSOLE_SRC / "router" / "index.ts").read_text(encoding="utf-8")
    paths = set(re.findall(r"page\(\s*'[^']+',\s*'(/[^']*)'", nav))
    paths.add("/overview")  # overview('<app>') pages: /overview/<app>
    paths |= set(re.findall(r"path: '(/[^':]*)'", router))
    assert "/" in paths and "/orders" in paths, f"page paths not found: {sorted(paths)}"
    return paths


def test_no_console_page_is_sent_to_the_backend():
    prefixes = _proxied_prefixes() | {"ws"}
    clashes = {path for path in _console_page_paths() if path.strip("/").split("/")[0] in prefixes}
    assert not clashes, f"console pages nginx would proxy: {sorted(clashes)}"


def test_the_old_console_address_redirects_to_the_root():
    """P-300: /console and /console/<page> answer 301 to the page at the root, for one release."""
    text = TEMPLATE.read_text(encoding="utf-8")
    assert re.search(r"location = /console \{[^}]*rewrite \^ / permanent;", text)
    assert re.search(
        r"location \^~ /console/ \{[^}]*rewrite \^/console\(/\.\*\)\$ \$1 permanent;", text
    )
    assert "absolute_redirect off;" in text


def test_the_backend_is_resolved_at_request_time():
    """A static ``proxy_pass http://server:8000`` is resolved once, when nginx starts: after a
    redeploy recreated only ``server`` (new address), the console got 502 until admin-web was
    recreated (v2.1.0, 2026-12-22). Every proxy_pass goes through a variable and a resolver."""
    text = TEMPLATE.read_text(encoding="utf-8")
    assert re.search(r"^\s*resolver \$\{NGINX_LOCAL_RESOLVERS\} valid=\d+s", text, re.M)
    assert re.search(r"set \$backend_upstream http://\$\{BACKEND_HOST\}:\$\{BACKEND_PORT\};", text)
    passes = re.findall(r"^\s*proxy_pass (\S+);", text, re.M)
    assert passes and all(p == "$backend_upstream" for p in passes), passes
    dockerfile = (TEMPLATE.parent / "Dockerfile").read_text(encoding="utf-8")
    assert "NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1" in dockerfile
