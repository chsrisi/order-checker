"""Compose overrides hand sensitive values to the server as file secrets (OPERATIONS "Secrets").

``config.get_config_value`` reads ``/run/secrets/<key lowercased>`` before the environment, so a
secret only reaches the setting if its compose name is the setting's name in lower case.
"""

from pathlib import Path

import yaml

BACKEND = Path(__file__).resolve().parents[1]


def _load(name: str) -> dict:
    return yaml.safe_load((BACKEND / name).read_text(encoding="utf-8"))


def _server_secret_sources(compose: dict) -> set[str]:
    entries = compose["services"]["server"].get("secrets", [])
    return {e if isinstance(e, str) else e["source"] for e in entries}


def test_tunnel_override_gives_the_server_the_access_secret_as_a_file():
    compose = _load("compose.tunnel.yaml")

    assert "device_access_client_secret" in _server_secret_sources(compose)
    assert compose["secrets"]["device_access_client_secret"] == {
        "file": "./.secrets/device_access_client_secret"
    }


def test_tunnel_override_keeps_the_tunnel_token_as_a_file():
    compose = _load("compose.tunnel.yaml")

    assert compose["secrets"]["cloudflared_token"] == {"file": "./.secrets/cloudflared_token"}


def test_access_secret_is_never_passed_through_the_environment():
    for name in ("compose.yaml", "compose.prod.yaml", "compose.tunnel.yaml"):
        text = (BACKEND / name).read_text(encoding="utf-8")
        assert "environment: DEVICE_ACCESS_CLIENT_SECRET" not in text, name
        assert "DEVICE_ACCESS_CLIENT_SECRET=" not in text, name
