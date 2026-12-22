"""Offline tests for the sandbox probe. No network.

cd tools/marketplace-sandbox && uv run --with pytest python -m pytest -q
"""

import email.message
import hashlib
import hmac
import io
import json
import urllib.error
import urllib.parse
from pathlib import Path

import compat
import pytest
import sandbox
import tts_client
from tts_client import Client, Config, Result, redact, sign

FIXTURE = Path(__file__).parent / "fixtures" / "order_synthetic.json"


def test_sign_excludes_sign_and_token_and_sorts_keys():
    params = {
        "timestamp": 1700000000,
        "app_key": "k",
        "shop_cipher": "c",
        "sign": "x",
        "access_token": "t",
    }
    base = (
        "secret"
        + "/order/202309/orders"
        + "app_keykshop_cipherctimestamp1700000000"
        + '{"a":1}'
        + "secret"
    )
    expected = hmac.new(b"secret", base.encode(), hashlib.sha256).hexdigest()
    assert sign("/order/202309/orders", params, '{"a":1}', "secret") == expected


def test_sign_matches_the_official_worked_example():
    # docs/external/tiktok-shop/sign-your-api-request.md, "Step-by-step breakdown".
    params = {"app_key": "29a39d", "timestamp": 1623812664, "sign": "ignored"}
    assert (
        sign("/authorization/202309/shops", params, "", "e59af819cc")
        == "b596b73e0cc6de07ac26f036364178ab16b0a907af13d43f0a0cd2345f582dc8"
    )


def test_sign_changes_with_body():
    params = {"app_key": "k", "timestamp": 1}
    assert sign("/p", params, "", "s") != sign("/p", params, "{}", "s")


def test_redact_hides_secrets():
    text = "https://x/api?app_key=k&app_secret=S&refresh_token=R&auth_code=C&sign=abc"
    out = redact(text)
    for secret in ("=S", "=R", "=C", "=abc"):
        assert secret not in out
    assert "app_key=k" in out


def test_orders_from_accepts_every_saved_shape():
    payload = json.loads(FIXTURE.read_text())
    one = payload["data"]["orders"][0]
    for shape in (payload, payload["data"], payload["data"]["orders"], one):
        assert [o["id"] for o in compat.orders_from(shape)] == [one["id"]]


def test_map_order_on_the_synthetic_fixture():
    order = compat.orders_from(json.loads(FIXTURE.read_text()))[0]
    m = compat.map_order(order)
    codes = {f.code for f in m.findings}

    assert m.order["status"] == "PROCESSED"
    assert m.order["ship_by"].startswith("2025-12-02")
    assert m.info == [
        {
            "package_number": "1154528977690660930",
            "logistics_status": "TO_FULFILL",
            "tracking_number": "JX1234567890",
            "pickup_code": None,
            "note": None,
        }
    ]
    assert m.recipient == {"name": "Synthetic Buyer", "city": "Jakarta Barat"}
    # One line per unit, folded per SKU.
    assert [(i["item_sku"], i["model_quantity_purchased"]) for i in m.items] == [
        ("SKU-0001", 2),
        (None, 1),
    ]
    # A numeric order id would be read as a Shopee SN by the client.
    assert "id_matches_sn_pattern" in codes
    assert "product_id_overflow" in codes
    assert "no_seller_sku" in codes
    assert "lines_per_unit" in codes


def test_unknown_status_and_missing_tracking():
    m = compat.map_order({"id": "A1", "status": "SOMETHING_NEW", "line_items": []})
    codes = {f.code for f in m.findings}
    assert {"status_unknown", "no_ship_by"} <= codes
    assert "id_matches_sn_pattern" not in codes

    m = compat.map_order({"id": "A2", "status": "IN_TRANSIT", "rts_sla_time": 1, "line_items": []})
    assert "no_tracking" in {f.code for f in m.findings}


def _unknown_codes(**order) -> set[str]:
    return {f.code for f in compat.unknowns(order)}


def test_a_known_order_raises_no_alarm():
    line = {"id": "1", "seller_sku": "A"}
    known = {"id": "9", "status": "IN_TRANSIT", "commerce_platform": "TIKTOK_SHOP"}
    assert _unknown_codes(**known, line_items=[line]) == set()


def test_every_case_never_seen_on_a_real_order_raises_an_alarm():
    base = {"id": "9", "status": "IN_TRANSIT", "commerce_platform": "TIKTOK_SHOP"}
    assert _unknown_codes(**{**base, "commerce_platform": "TOKOPEDIA"}) == set()
    assert _unknown_codes(**{**base, "commerce_platform": "NEW"}) == {"platform_unknown"}
    assert _unknown_codes(id="9", status="IN_TRANSIT") == {"platform_unknown"}
    assert _unknown_codes(**{**base, "status": "UNPAID"}) == {"status_unverified"}
    assert _unknown_codes(**{**base, "status": "NEW"}) == {"status_unknown"}
    bundle = [{"id": "1", "combined_listing_skus": [{"sku_count": 2}]}]
    assert _unknown_codes(**base, line_items=bundle) == {"bundle_unverified"}


@pytest.mark.parametrize("extra", [[], ["--json"]])
def test_compat_is_loud_about_unknowns_on_stderr(tmp_path, capsys, extra):
    f = tmp_path / "o.json"
    f.write_text(
        json.dumps([{"id": "576400000000001234", "commerce_platform": "OTHER", "status": "X"}])
    )
    assert not sandbox.main(["compat", str(f), *extra])
    err = capsys.readouterr().err
    assert "!!! UNKNOWN" in err
    assert "platform_unknown" in err and "status_unknown" in err
    assert "…1234" in err and "576400000000001234" not in err


def test_report_lists_unread_keys():
    rep = compat.report(compat.orders_from(json.loads(FIXTURE.read_text())))
    assert rep["orders"] == 1
    assert "user_id" in rep["unread_order_keys"]


# --- error saving, deliberately broken requests, auth flow -----------------------------------


class _Resp(io.BytesIO):
    status = 200
    headers = None


def _client(**kw) -> Client:
    cfg = Config(app_key="k", app_secret="s", access_token="t", shop_cipher="c", service_id="svc")
    return Client(cfg, **kw)


def _capture(monkeypatch, body: dict, status: int = 200, headers: dict | None = None) -> list:
    """Stub urlopen; return the list the sent requests land in."""
    sent = []

    def fake_urlopen(req, timeout):
        sent.append(req)
        raw = json.dumps(body).encode()
        if status != 200:
            hdrs = email.message.Message()
            for k, v in (headers or {}).items():
                hdrs[k] = v
            raise urllib.error.HTTPError(req.full_url, status, "err", hdrs, io.BytesIO(raw))
        return _Resp(raw)

    monkeypatch.setattr(tts_client.urllib.request, "urlopen", fake_urlopen)
    return sent


def _query(req) -> dict:
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(req.full_url).query))


def test_api_error_keeps_the_envelope(monkeypatch):
    envelope = {"code": 106001, "message": "invalid sign", "request_id": "R1"}
    _capture(monkeypatch, envelope)
    with pytest.raises(tts_client.ApiError) as exc:
        _client().call("GET", "/p")
    assert exc.value.result.envelope == envelope
    assert exc.value.code == 106001


def test_error_response_is_saved(monkeypatch, tmp_path):
    envelope = {"code": 105002, "message": "expired", "request_id": "R2"}
    _capture(monkeypatch, envelope, status=401)
    monkeypatch.setattr(sandbox, "OUT", tmp_path)
    monkeypatch.setattr(sandbox, "HERE", tmp_path)
    monkeypatch.setattr(Config, "from_env", classmethod(lambda cls, _: _client().config))

    assert sandbox.main(["shops"]) == 1
    [saved] = tmp_path.glob("*-shops-error.json")
    assert json.loads(saved.read_text()) == envelope
    line = json.loads((tmp_path / "calls.jsonl").read_text())
    assert (line["status"], line["code"], line["request_id"]) == (401, 105002, "R2")


def test_save_never_overwrites_a_response_from_the_same_second(monkeypatch, tmp_path):
    monkeypatch.setattr(sandbox, "OUT", tmp_path)
    monkeypatch.setattr(sandbox, "HERE", tmp_path)
    first = Result("GET", "/a", "u", 400, 1, {"code": 1})
    second = Result("GET", "/b", "u", 401, 1, {"code": 2})

    paths = [sandbox.save("raw-error", first), sandbox.save("raw-error", second)]

    assert paths[0] != paths[1]
    assert [json.loads(p.read_text())["code"] for p in paths] == [1, 2]


def test_rate_limit_retry_after_is_logged(monkeypatch, tmp_path):
    envelope = {"code": 36009002, "message": "Too many requests", "request_id": "R3"}
    _capture(monkeypatch, envelope, status=429, headers={"Retry-After": "2"})
    monkeypatch.setattr(sandbox, "OUT", tmp_path)
    monkeypatch.setattr(sandbox, "HERE", tmp_path)
    monkeypatch.setattr(Config, "from_env", classmethod(lambda cls, _: _client().config))

    assert sandbox.main(["shops"]) == 1
    line = json.loads((tmp_path / "calls.jsonl").read_text())
    assert (line["status"], line["code"], line["retry_after"]) == (429, 36009002, "2")
    assert line["message"] == "Too many requests"


def test_bad_sign_and_ts_offset(monkeypatch):
    sent = _capture(monkeypatch, {"code": 0, "data": {}})
    monkeypatch.setattr(tts_client.time, "time", lambda: 1_700_000_000)
    _client().call("GET", "/p")
    _client(bad_sign=True, ts_offset=-600).call("GET", "/p")
    good, bad = (_query(r) for r in sent)

    assert good["timestamp"] == "1700000000" and bad["timestamp"] == "1699999400"
    expected_bad = sign("/p", {k: v for k, v in bad.items() if k != "sign"}, "", "s")
    assert bad["sign"] == expected_bad[::-1] != expected_bad
    assert good["sign"] == sign("/p", {k: v for k, v in good.items() if k != "sign"}, "", "s")


def test_token_get_matches_the_documented_request(monkeypatch):
    sent = _capture(monkeypatch, {"code": 0, "data": {}})
    _client().token_get("TTP_code")
    [req] = sent
    assert req.get_method() == "GET"
    assert req.full_url.startswith("https://auth.tiktok-shops.com/api/v2/token/get?")
    assert _query(req) == {
        "app_key": "k",
        "app_secret": "s",
        "auth_code": "TTP_code",
        "grant_type": "authorized_code",
    }


def test_token_summary_reads_timestamps_and_hides_tokens(capsys):
    now = 1_700_000_000
    data = {
        "access_token": "TTP_SECRET_A",
        "refresh_token": "TTP_SECRET_R",
        "access_token_expire_in": now + 7 * 86400,
        "refresh_token_expire_in": now + 365 * 86400,
        "user_type": 0,
        "seller_base_region": "ID",
        "granted_scopes": ["seller.order.read"],
    }
    sandbox.token_summary(
        Result("GET", "/x", "u", 200, 1, {"code": 0, "data": data}), write=False, now=now
    )
    out = capsys.readouterr().out
    assert "7.0 days left" in out and "365.0 days left" in out
    assert "TTP_SECRET" not in out
    assert "seller.order.read" in out
    assert "not 0" not in out


def test_authorize_link():
    url = tts_client.authorize_link("svc", "st8")
    assert url == "https://services.tiktokshop.com/open/authorize?service_id=svc&state=st8"


# --- shapes from the Get Order List / Get Order Detail pages -----------------------------------


def _line(**kw):
    return {"id": "L", "product_id": "1", "sku_id": "2", "seller_sku": "S", **kw}


def test_virtual_bundle_and_gift_lines_are_reported():
    order = {
        "id": "A3",
        "status": "AWAITING_SHIPMENT",
        "rts_sla_time": 1,
        "line_items": [
            _line(
                seller_sku="HAMPER",
                combined_listing_skus=[
                    {"seller_sku": "KUE-A", "sku_count": 2},
                    {"seller_sku": "KUE-B", "sku_count": 1},
                ],
            ),
            _line(id="G", sku_id="3", seller_sku="FREE", is_gift=True),
        ],
    }
    findings = {f.code: f.text for f in compat.map_order(order).findings}
    assert "KUE-A x2, KUE-B x1" in findings["virtual_bundle"]
    assert "FREE" in findings["gift_line"]


def test_missing_city_is_expected_before_payment_and_after_cancel():
    address = {"name": "x", "district_info": []}
    for status, code in (
        ("ON_HOLD", "no_city_expected"),
        ("CANCELLED", "no_city_expected"),
        ("AWAITING_SHIPMENT", "no_city"),
    ):
        order = {
            "id": "A4",
            "status": status,
            "rts_sla_time": 1,
            "recipient_address": address,
            "line_items": [],
        }
        assert code in {f.code for f in compat.map_order(order).findings}, status


def test_orders_search_window_by_update_time(monkeypatch):
    sent = _capture(monkeypatch, {"code": 0, "data": {"orders": [], "next_page_token": ""}})
    monkeypatch.setattr(sandbox, "save", lambda *a: None)
    monkeypatch.setattr(sandbox.time, "time", lambda: 1_700_000_000)
    args = sandbox.argparse.Namespace(by="update", days=1, status=None, page_size=100, max_pages=1)
    sandbox.cmd_orders_search(_client(), args)
    [req] = sent
    assert json.loads(req.data) == {
        "update_time_ge": 1_700_000_000 - 86400,
        "update_time_lt": 1_700_000_000,
    }
    assert _query(req)["sort_field"] == "update_time"


# --- shipping and labels: Development Shop only (SHIPPING_LABELS_SPEC §4.1) -----------------


def _dev_config(shop: str = "dev", dev: str = "dev") -> Config:
    return Config(
        app_key="k", app_secret="s", access_token="t", shop_cipher=shop, dev_shop_cipher=dev
    )


@pytest.mark.parametrize(
    "argv",
    [
        ["ship", "1234567890"],
        ["label", "1234567890"],
        ["raw", "POST", "/fulfillment/202309/packages/ship"],
        ["raw", "post", "/anything"],
    ],
)
@pytest.mark.parametrize("shop, dev", [("real", "dev"), ("real", ""), ("", "")])
def test_writes_and_labels_refuse_a_shop_that_is_not_the_dev_shop(monkeypatch, argv, shop, dev):
    monkeypatch.setattr(Config, "from_env", classmethod(lambda cls, _: _dev_config(shop, dev)))
    sent = _capture(monkeypatch, {"code": 0, "data": {}})
    with pytest.raises(sandbox.NotDevShop):
        sandbox.main(argv)
    assert sent == []


def test_raw_get_is_not_guarded(monkeypatch, tmp_path):
    monkeypatch.setattr(sandbox, "OUT", tmp_path)
    monkeypatch.setattr(sandbox, "HERE", tmp_path)
    monkeypatch.setattr(Config, "from_env", classmethod(lambda cls, _: _dev_config("real", "")))
    sent = _capture(monkeypatch, {"code": 0, "data": {}})
    sandbox.main(["raw", "GET", "/fulfillment/202309/packages/1"])
    assert len(sent) == 1


def test_ship_sends_one_package_and_reports_package_errors(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(sandbox, "OUT", tmp_path)
    monkeypatch.setattr(sandbox, "HERE", tmp_path)
    monkeypatch.setattr(Config, "from_env", classmethod(lambda cls, _: _dev_config()))
    body = {
        "code": 0,
        "data": {"errors": [{"code": 10007014, "message": "package in freeze status"}]},
    }
    sent = _capture(monkeypatch, body)
    sandbox.main(["ship", "1234567890", "--handover", "DROP_OFF"])
    (req,) = sent
    assert req.get_method() == "POST"
    assert urllib.parse.urlsplit(req.full_url).path == sandbox.PATH_SHIP
    assert json.loads(req.data) == {
        "packages": [{"id": "1234567890", "handover_method": "DROP_OFF"}]
    }
    assert "package error 10007014" in capsys.readouterr().out


def test_label_asks_for_the_document_and_size(monkeypatch, tmp_path):
    monkeypatch.setattr(sandbox, "OUT", tmp_path)
    monkeypatch.setattr(sandbox, "HERE", tmp_path)
    monkeypatch.setattr(Config, "from_env", classmethod(lambda cls, _: _dev_config()))
    sent = _capture(
        monkeypatch,
        {"code": 0, "data": {"doc_url": "https://x.invalid/d", "tracking_number": "T1"}},
    )
    sandbox.main(["label", "1234567890", "--size", "A6"])
    (req,) = sent
    assert urllib.parse.urlsplit(req.full_url).path == sandbox.PATH_LABEL.format(
        package_id="1234567890"
    )
    q = _query(req)
    assert (q["document_type"], q["document_size"], q["shop_cipher"]) == (
        "SHIPPING_LABEL",
        "A6",
        "dev",
    )


@pytest.mark.parametrize(
    "url", ["file:///etc/passwd", "http://x.invalid/d", "ftp://x.invalid/d", "https:///nohost", ""]
)
def test_download_refuses_anything_but_https(monkeypatch, tmp_path, url):
    monkeypatch.setattr(sandbox, "OUT", tmp_path)
    sent = _capture(monkeypatch, {})
    with pytest.raises(SystemExit):
        sandbox.download(url, "label-0000")
    assert sent == []
    assert list(tmp_path.iterdir()) == []


def test_download_saves_an_https_document(monkeypatch, tmp_path):
    monkeypatch.setattr(sandbox, "OUT", tmp_path)
    monkeypatch.setattr(sandbox, "HERE", tmp_path)
    sent = _capture(monkeypatch, {"pdf": True})
    path = sandbox.download("https://x.invalid/doc", "label-0000")
    (req,) = sent
    assert req.full_url == "https://x.invalid/doc"
    assert path.suffix == ".pdf" and path.read_bytes() == b'{"pdf": true}'
