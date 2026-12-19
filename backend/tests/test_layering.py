"""The backend's layers (docs/CODE_RULES.md §1): imports flow routers → services → queries and
managers → models, never back up. Checked on the source, so a new upward import fails here."""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"

# Pure modules: no I/O, no session, no state. Any layer may import them (CODE_RULES.md §1.1).
# They sit under services/ for now; §3 recommends a domain/ package for them.
PURE = ("services.order_times", "services.tiktok.mapping")

# Known exceptions, each with its reason; CODE_RULES.md §3 recommends removing them.
# order_payload loads the catalog in batches on a session it is given and builds payloads;
# queries share its loader. §3: move the loader into queries/, keep the payloads in services.
ALLOWED = {
    ("services/queries/tasks.py", "services.order_payload"),
    ("services/queries/order_issues.py", "services.order_payload"),
}


def _imports(path: Path) -> set[str]:
    """Absolute dotted module names (``services.order_payload``) that ``path`` imports."""
    rel = path.relative_to(SRC).with_suffix("")
    package = list(rel.parts[:-1])
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and node.level:
            base = package[: len(package) - node.level + 1] if node.level > 1 else package
            module = [*base, *(node.module.split(".") if node.module else [])]
            found.add(".".join(module))
            found.update(".".join([*module, a.name]) for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
        elif isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
    return found


def _violations(folder: str, forbidden) -> list[str]:
    bad = []
    for path in sorted((SRC / folder).rglob("*.py")):
        rel = str(path.relative_to(SRC))
        for module in _imports(path):
            pure = module.startswith(PURE)
            allowed = any(rel == f and module.startswith(m) for f, m in ALLOWED)
            if forbidden(module) and not pure and not allowed:
                bad.append(f"{rel} imports {module}")
    return bad


def _is_service(module: str) -> bool:
    parts = module.split(".")
    return (
        len(parts) >= 2
        and parts[0] == "services"
        and parts[1] not in ("queries", "managers")
        and not parts[1].startswith("__")
    )


def test_queries_import_no_service_manager_or_router():
    assert (
        _violations(
            "services/queries",
            lambda m: _is_service(m) or m.startswith(("routers", "services.managers")),
        )
        == []
    )


def test_routers_open_no_session():
    """Routers call services (or queries for a plain read); sessions belong below them."""
    assert (
        _violations(
            "routers",
            lambda m: m.startswith("sqlalchemy") or m.startswith("services.queries.engine"),
        )
        == []
    )


def test_services_import_no_router():
    assert _violations("services", lambda m: m.startswith("routers")) == []


def test_pure_modules_stay_pure():
    io = ("sqlalchemy", "aiohttp", "fastapi", "redis", "services.queries", "services.managers")
    for module in PURE:
        path = SRC / (module.replace(".", "/") + ".py")
        assert [m for m in _imports(path) if m.startswith(io)] == [], module
