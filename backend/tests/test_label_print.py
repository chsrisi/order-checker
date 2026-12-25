"""T22.2 (P-309, P-310, P-313; LABEL_PRINTING_DELTA D8, D10, D14, D15): the print path."""

import logging

import pytest

from src.domain.labels import config
from src.services import label_print as lp

ZPL = b"^XA^FDtest^FS^XZ\n"


@pytest.fixture
def settings(monkeypatch, tmp_path):
    values = {"LABEL_DRY_RUN_DIR": str(tmp_path)}
    monkeypatch.setattr(lp, "get_config_value", lambda k, d=None: values.get(k, d))
    return values


@pytest.fixture
def small():
    return config.load().stock("small")


async def _send(stock, **kw):
    return await lp.send(
        ZPL,
        stock,
        actor="admin1",
        kind="item",
        layout="item_small",
        subjects=["A01_009"],
        labels=2,
        **kw,
    )


def test_mode_defaults_to_off_and_refuses_unknown_values(settings, caplog):
    assert lp.print_mode() == "off"
    settings["LABEL_PRINT"] = " CUPS "
    assert lp.print_mode() == "cups"
    settings["LABEL_PRINT"] = "lpr"
    with caplog.at_level(logging.ERROR, logger="backend.services.label_print"):
        assert lp.print_mode() == "off"
    assert any(getattr(r, "event", "") == "labels.print.mode_invalid" for r in caplog.records)


def test_cups_server_default(settings):
    assert lp.cups_server() == "host.docker.internal:631"
    settings["LABEL_CUPS_SERVER"] = "localhost:631"
    assert lp.cups_server() == "localhost:631"


async def test_off_refuses_printing(settings, small):
    with pytest.raises(lp.PrintingOff):
        await _send(small)


async def test_dry_run_writes_the_job(settings, small, tmp_path, caplog):
    settings["LABEL_PRINT"] = "dry_run"
    with caplog.at_level(logging.INFO, logger="backend.services.label_print"):
        result = await _send(small)
    assert result.mode == "dry_run" and result.job_id.startswith("dry-run:")
    files = list(tmp_path.glob("*-labels_small.zpl"))
    assert len(files) == 1 and files[0].read_bytes() == ZPL
    record = next(r for r in caplog.records if getattr(r, "event", "") == "labels.print")
    assert (record.actor, record.stock, record.queue, record.labels, record.job_id) == (
        "admin1",
        "small",
        "labels_small",
        2,
        result.job_id,
    )
    assert record.subjects == ["A01_009"]


async def test_cups_builds_the_lp_call_and_returns_the_job_id(settings, small, monkeypatch):
    settings["LABEL_PRINT"] = "cups"
    calls = []

    async def fake_run(args, stdin=None):
        calls.append((args, stdin))
        return 0, "request id is labels_small-42 (1 file(s))\n", ""

    monkeypatch.setattr(lp, "_run", fake_run)
    result = await _send(small)
    assert result.job_id == "labels_small-42"
    args, stdin = calls[0]
    assert args == [
        "lp",
        "-h",
        "host.docker.internal:631",
        "-d",
        "labels_small",
        "-o",
        "raw",
        "-t",
        "labels item",
    ]
    assert stdin == ZPL


async def test_each_stock_prints_to_its_own_queue(settings, monkeypatch):
    settings["LABEL_PRINT"] = "cups"
    seen = []

    async def fake_run(args, stdin=None):
        seen.append(args[args.index("-d") + 1])
        return 0, "request id is x-1 (1 file(s))", ""

    monkeypatch.setattr(lp, "_run", fake_run)
    cfg = config.load()
    await _send(cfg.stock("small"))
    await _send(cfg.stock("big"))
    assert seen == ["labels_small", "labels_big"]


async def test_cups_error_is_surfaced(settings, small, monkeypatch, caplog):
    settings["LABEL_PRINT"] = "cups"

    async def fake_run(args, stdin=None):
        return 1, "", "lp: The printer or class does not exist.\n"

    monkeypatch.setattr(lp, "_run", fake_run)
    with pytest.raises(lp.PrintFailed, match="does not exist"):
        await _send(small)
    assert any(getattr(r, "event", "") == "labels.print.failed" for r in caplog.records)


async def test_missing_lp_binary_is_a_print_failure(settings, small, monkeypatch):
    settings["LABEL_PRINT"] = "cups"
    monkeypatch.setenv("PATH", "/nonexistent")
    with pytest.raises(lp.PrintFailed, match="not installed"):
        await _send(small)


@pytest.mark.parametrize(
    ("out", "state"),
    [
        ("printer labels_small is idle.  enabled since Sun 13 Dec 2026\n", "idle"),
        ("printer labels_small now printing labels_small-3.  enabled since …\n", "printing"),
        ("printer labels_small disabled since Sun 13 Dec 2026 -\n\tPaused\n", "disabled"),
    ],
)
async def test_queue_state(settings, small, monkeypatch, out, state):
    settings["LABEL_PRINT"] = "cups"

    async def fake_run(args, stdin=None):
        assert args == ["lpstat", "-h", "host.docker.internal:631", "-p", "labels_small"]
        return 0, out, ""

    monkeypatch.setattr(lp, "_run", fake_run)
    assert (await lp.queue_state(small.queue)).state == state


async def test_queue_state_unknown_when_not_printing_or_unreachable(settings, small, monkeypatch):
    assert (await lp.queue_state(small.queue)).state == "unknown"
    settings["LABEL_PRINT"] = "cups"

    async def fake_run(args, stdin=None):
        return 1, "", "lpstat: Unable to connect to server.\n"

    monkeypatch.setattr(lp, "_run", fake_run)
    q = await lp.queue_state(small.queue)
    assert q.state == "unknown" and "Unable to connect" in q.detail
