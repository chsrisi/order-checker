"""Compose overrides: file secrets (OPERATIONS "Secrets") and client IPs behind the tunnel.

``config.get_config_value`` reads ``/run/secrets/<key lowercased>`` before the environment, so a
secret only reaches the setting if its compose name is the setting's name in lower case.
"""

import ipaddress
from pathlib import Path

import uvicorn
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


# ---- client IPs behind the tunnel (OPERATIONS "Domain access") ----


def _default(value: str) -> str:
    """`${VAR:-default}` → default; a plain value is returned as is."""
    if value.startswith("${") and ":-" in value:
        return value.split(":-", 1)[1].rstrip("}")
    return value


def _server_env(compose: dict) -> dict[str, str]:
    env = compose["services"]["server"].get("environment", [])
    if isinstance(env, dict):
        return {k: str(v) for k, v in env.items()}
    return dict(item.split("=", 1) for item in env)


def test_server_trusts_forwarded_headers_only_from_cloudflared():
    compose = _load("compose.tunnel.yaml")
    trusted = _server_env(compose)["FORWARDED_ALLOW_IPS"]
    cloudflared_ip = compose["services"]["cloudflared"]["networks"]["tunnel"]["ipv4_address"]

    assert trusted == cloudflared_ip
    assert "*" not in trusted and "/" not in trusted and "," not in trusted


def test_cloudflared_is_only_on_the_pinned_tunnel_network():
    compose = _load("compose.tunnel.yaml")
    cloudflared = compose["services"]["cloudflared"]
    subnet = ipaddress.ip_network(
        _default(compose["networks"]["tunnel"]["ipam"]["config"][0]["subnet"])
    )
    address = ipaddress.ip_address(_default(cloudflared["networks"]["tunnel"]["ipv4_address"]))

    assert set(cloudflared["networks"]) == {"tunnel"}
    assert address in subnet
    assert address != next(subnet.hosts())  # .1 is the gateway
    for service in ("server", "admin-web"):
        assert "tunnel" in compose["services"][service]["networks"], service


def test_dynamic_addresses_never_reach_cloudflareds_fixed_one():
    """Docker hands the lowest free address to whichever service starts first. Without an
    ip_range the server took cloudflared's fixed address and cloudflared failed to start
    ("Address already in use", v0.10.0 deploy)."""
    compose = _load("compose.tunnel.yaml")
    config = compose["networks"]["tunnel"]["ipam"]["config"][0]
    subnet = ipaddress.ip_network(_default(config["subnet"]))
    pool = ipaddress.ip_network(_default(config["ip_range"]))
    fixed = ipaddress.ip_address(
        _default(compose["services"]["cloudflared"]["networks"]["tunnel"]["ipv4_address"])
    )
    usable = [a for a in pool if a not in (subnet.network_address, subnet.broadcast_address)]
    gateway = next(subnet.hosts())

    assert pool.subnet_of(subnet)
    assert fixed not in pool
    assert gateway not in pool
    # server and admin-web are the two dynamic members, even if Docker skips the pool's first address
    assert len(usable) - 1 >= 2


def test_uvicorn_reads_the_trust_list_from_the_environment(monkeypatch):
    monkeypatch.setenv("FORWARDED_ALLOW_IPS", "10.254.254.2")

    config = uvicorn.Config("src.main:app")

    assert config.proxy_headers is True
    assert config.forwarded_allow_ips == "10.254.254.2"
