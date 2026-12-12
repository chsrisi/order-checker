"""T18.4: ``scripts.tiktok_connect`` (P-275)."""

import pytest

from scripts import tiktok_connect as script
from src.services.tiktok import client as tt
from src.services.tiktok.tokens import TikTokAuth


def test_the_code_is_read_from_the_redirect_and_the_state_checked():
    address = "https://example.test/cb?code=abc&state=s1&shop_region=ID"
    assert script.code_from_redirect(address, "s1") == "abc"
    assert script.code_from_redirect("  " + address + "\n", "s1") == "abc"


@pytest.mark.parametrize(
    ("address", "state"),
    [
        ("https://example.test/cb?code=abc&state=other", "s1"),
        ("https://example.test/cb?code=abc", "s1"),
        ("https://example.test/cb?state=s1", "s1"),
        ("abc", None),
    ],
)
def test_a_redirect_with_another_state_or_no_code_is_refused(address, state):
    with pytest.raises(SystemExit):
        script.code_from_redirect(address, state)


def test_a_dev_shop_redirect_needs_no_state():
    assert script.code_from_redirect("https://x.test/?code=abc", None) == "abc"


class Tokens:
    def __init__(self):
        self.connected = []

    async def load(self):
        return None

    async def connect(self, client, code, shop_id=None):
        self.connected.append((code, shop_id))
        return TikTokAuth("AT", "RT", 1_700_000_000 + 7 * 86400, 2_000_000_000, "7", "c", "Shop")


@pytest.fixture
def configured(monkeypatch):
    values = {"TIKTOK_APP_KEY": "k", "TIKTOK_APP_SECRET": "s", "TIKTOK_SERVICE_ID": "svc"}
    monkeypatch.setattr(tt, "get_config_value", lambda k, d=None: values.get(k))
    audits = []
    monkeypatch.setattr(script.queries, "record_audit", lambda *a, **kw: audits.append((a, kw)))
    return audits


def test_the_link_carries_this_runs_state_and_the_answer_prints_no_token(configured, capsys):
    tokens = Tokens()
    asked = []

    def ask(prompt):
        link = next(x for x in capsys.readouterr().out.splitlines() if x.startswith("https"))
        state = link.split("state=")[1]
        asked.append(link)
        return f"https://cb.test/?code=the-code&state={state}"

    out = script.main([], ask=ask, tokens=tokens)
    assert asked[0].startswith(tt.AUTHORIZE_URL + "?service_id=svc&state=")
    assert tokens.connected == [("the-code", None)]
    assert "Shop" in out and "AT" not in out.replace("authorization", "")
    assert configured[0][0][1] == "tiktok.connect" and "ok" not in configured[0][1]


def test_a_wrong_state_never_exchanges_the_code(configured):
    tokens = Tokens()
    with pytest.raises(SystemExit):
        script.main([], ask=lambda _: "https://cb.test/?code=c&state=forged", tokens=tokens)
    assert tokens.connected == [] and configured == []


def test_status_without_a_connection(configured):
    assert script.main(["--status"], tokens=Tokens()) == "TikTok Shop is not connected"
