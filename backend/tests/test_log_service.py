"""T11.5: the dev log viewer (DEV_SCOPE_DELTA DQ10-DQ11, P-54)."""

import json
import os

import pytest
from fastapi.testclient import TestClient

from src.models import User
from src.services import auth_service, log_service
from src.services.log_service import Filters, mask, mask_text, read


def line(n, level="INFO", logger="backend.x", **extra):
    return json.dumps(
        {
            "timestamp": f"2026-12-04T00:00:{n:02d}+00:00",
            "level": level,
            "logger": logger,
            "message": f"line {n}",
            "request_id": f"r{n}",
            **extra,
        }
    )


@pytest.fixture
def logs(tmp_path, monkeypatch):
    values = {"LOG_DIR": str(tmp_path)}
    monkeypatch.setattr(log_service, "get_config_value", lambda k, d=None: values.get(k, d))
    monkeypatch.setattr(log_service, "get_config_int", lambda k, d=None: 2)

    def write(name, lines):
        (tmp_path / name).write_text("".join(f"{x}\n" for x in lines))

    return tmp_path, write


def messages(page):
    return [e["message"] for e in page["entries"]]


def test_no_log_file_is_an_empty_page(logs):
    assert read(Filters()) == {"entries": [], "next": None}


def test_newest_first_across_the_rotation_and_paging(logs):
    _, write = logs
    write("backend.log.1", [line(1), line(2), line(3)])
    write("backend.log", [line(4), line(5)])
    first = read(Filters(), limit=3)
    assert messages(first) == ["line 5", "line 4", "line 3"]
    rest = read(Filters(), before=first["next"], limit=3)
    assert messages(rest) == ["line 2", "line 1"]
    assert rest["next"] is None


def test_a_cursor_survives_a_rotation(logs):
    """The cursor names the file by inode: after a rename the next page still continues."""
    path, write = logs
    write("backend.log", [line(1), line(2), line(3)])
    first = read(Filters(), limit=2)
    os.rename(path / "backend.log", path / "backend.log.1")  # what RotatingFileHandler does
    write("backend.log", [line(4)])
    assert messages(read(Filters(), before=first["next"], limit=5)) == ["line 1"]


def test_long_files_read_across_blocks(logs, monkeypatch):
    monkeypatch.setattr(log_service, "BLOCK", 50)  # many blocks, lines cut across them
    _, write = logs
    write("backend.log", [line(n) for n in range(30)])
    assert messages(read(Filters(), limit=500)) == [f"line {n}" for n in reversed(range(30))]


def test_filters(logs):
    _, write = logs
    write(
        "backend.log",
        [
            line(1, "DEBUG", "backend.services.shopee"),
            line(2, "WARNING", "backend.services.shopee"),
            line(3, "ERROR", "backend.routers.admin"),
        ],
    )
    assert messages(read(Filters(level="WARNING"))) == ["line 3", "line 2"]
    assert messages(read(Filters(logger_prefix="backend.services"))) == ["line 2", "line 1"]
    assert messages(read(Filters(request_id="r1"))) == ["line 1"]
    assert messages(read(Filters(text="LINE 3"))) == ["line 3"]


def test_text_lines_are_shown_raw(logs):
    _, write = logs
    write("backend.log", ["2026-12-04 01:00:00 ERROR backend.x request_id=- boom", "not a log"])
    entries = read(Filters())["entries"]
    assert entries[0]["raw"] is True and entries[0]["message"] == "not a log"
    assert entries[1]["level"] == "ERROR"
    assert [e["message"] for e in read(Filters(level="ERROR"))["entries"]] == [
        "2026-12-04 01:00:00 ERROR backend.x request_id=- boom"
    ]


@pytest.mark.parametrize(
    "text, hidden",
    [
        ("Bearer eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiJhIn0.c2lnbmF0dXJl", "eyJhbGciOiJSUzI1NiJ9"),
        ("partner key shpk1234567890abcdef", "shpk1234567890abcdef"),
        ("url?access_token=ABC123&shop_id=1", "ABC123"),
        ('{"refresh_token": "XYZ789"}', "XYZ789"),
        ("password=hunter22", "hunter22"),
        ("PARTNER_KEY: s3cr3t", "s3cr3t"),
    ],
)
def test_mask_text(text, hidden):
    assert hidden not in mask_text(text)


def test_mask_leaves_ordinary_words_alone():
    assert mask_text("monkey business, keys=3 and code=item_not_found") == (
        "monkey business, keys=*** and code=item_not_found"
    )


def test_mask_fields_by_name():
    entry = {"message": "ok", "access_token": "A", "password_hash": "H", "extra": {"api_key": "K"}}
    assert mask(entry) == {
        "message": "ok",
        "access_token": "***",
        "password_hash": "***",
        "extra": {"api_key": "***"},
    }
    assert mask({"token": None, "request_id": "-"}) == {"token": None, "request_id": "-"}


def test_entries_come_back_masked(logs):
    _, write = logs
    write("backend.log", [line(1, refresh_token="SECRET1", note="sign=SECRET2")])
    entry = read(Filters())["entries"][0]
    assert "SECRET1" not in json.dumps(entry) and "SECRET2" not in json.dumps(entry)
    assert entry["cursor"]


@pytest.fixture
def as_role():
    from src.main import app

    def login(scope):
        app.dependency_overrides[auth_service.get_current_user] = lambda: User(
            username="u", password_hash="x", scope=scope
        )
        return TestClient(app)

    yield login
    app.dependency_overrides.pop(auth_service.get_current_user, None)


def test_endpoint_is_dev_only_and_validates(as_role, logs):
    _, write = logs
    write("backend.log", [line(1), line(2, "ERROR")])
    assert as_role("admin").get("/admin/dev/logs").status_code == 403
    client = as_role("dev")
    response = client.get("/admin/dev/logs?level=ERROR&limit=10")
    assert response.status_code == 200
    assert messages(response.json()) == ["line 2"]
    assert client.get("/admin/dev/logs?level=LOUD").status_code == 422
    assert client.get("/admin/dev/logs?before=../etc").status_code == 422
