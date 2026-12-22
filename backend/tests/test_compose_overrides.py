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


def _tunnel_address(compose: dict, service: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    return ipaddress.ip_address(
        _default(compose["services"][service]["networks"]["tunnel"]["ipv4_address"])
    )


def test_every_tunnel_member_has_its_own_fixed_address():
    """Nothing on the tunnel network is left to Docker's allocator. A dynamic member took
    cloudflared's fixed address in the v0.10.0 window ("Address already in use"), and an
    ip_range failed on the server ("no available IPv4 addresses", v0.11.0)."""
    compose = _load("compose.tunnel.yaml")
    config = compose["networks"]["tunnel"]["ipam"]["config"][0]
    subnet = ipaddress.ip_network(_default(config["subnet"]))
    hosts = list(subnet.hosts())
    members = ("server", "admin-web", "cloudflared")
    addresses = {service: _tunnel_address(compose, service) for service in members}

    assert "ip_range" not in config
    assert len(set(addresses.values())) == len(members)
    for service, address in addresses.items():
        assert address in hosts, service
        assert address != hosts[0], service  # .1 is the gateway
    assert addresses == {
        "server": hosts[1],
        "admin-web": hosts[2],
        "cloudflared": hosts[-1],
    }
    # no other service joins the network without an address
    for name, service in compose["services"].items():
        if "tunnel" in (service.get("networks") or {}):
            assert name in members, name


def test_uvicorn_reads_the_trust_list_from_the_environment(monkeypatch):
    monkeypatch.setenv("FORWARDED_ALLOW_IPS", "10.254.254.6")

    config = uvicorn.Config("src.main:app")

    assert config.proxy_headers is True
    assert config.forwarded_allow_ips == "10.254.254.6"


# ---- the sister services override (T24.4, UNIFIED_LOGIN_SPEC F1, P-335) ----


def _networks(service: dict) -> set[str]:
    nets = service.get("networks", [])
    return set(nets) if isinstance(nets, (dict, list)) else set()


def test_oc_internal_is_only_on_default_and_sister_internal():
    compose = _load("compose.sister.yaml")
    internal = compose["services"]["oc-internal"]
    assert _networks(internal) == {"default", "sister-internal"}
    assert "ports" not in internal and "expose" not in internal
    assert compose["networks"]["sister-internal"] == {"external": True, "name": "sister-internal"}


def test_oc_internal_runs_only_the_internal_app():
    internal = _load("compose.sister.yaml")["services"]["oc-internal"]
    assert internal["command"] == [
        "uvicorn",
        "src.internal_app:app",
        "--host",
        "0.0.0.0",
        "--port",
        "8001",
    ]
    assert "alembic" not in str(internal["command"])  # the server owns migrations


def test_oc_internal_gets_only_the_secrets_it_needs():
    internal = _load("compose.sister.yaml")["services"]["oc-internal"]
    sources = {e if isinstance(e, str) else e["source"] for e in internal["secrets"]}
    assert sources == {"database_url", "redis_url"}
    assert "volumes" not in internal  # no data/keys, no releases, no logs


def test_the_server_never_joins_sister_internal():
    # compose.prod.yaml uses !reset / !override, which plain YAML can't load: checked as text.
    assert "server" not in _load("compose.sister.yaml")["services"]
    for name in ("compose.yaml", "compose.prod.yaml", "compose.tunnel.yaml"):
        assert "sister-internal" not in (BACKEND / name).read_text(encoding="utf-8"), name
