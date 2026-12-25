"""Sending label jobs to the Zebras, and the A4 warehouse map to the Epson (IMPLEMENTATION_PLAN T22.2; P-309, P-310, P-313;
LABEL_PRINTING_FINDINGS LP1-LP10; LABEL_PRINTING_DELTA D8, D10, D14, D15).

``LABEL_PRINT`` (documented block, OPERATIONS "Label printers"):

* ``off`` (default): preview and download only; printing answers 409.
* ``dry_run``: the job is written to ``LABEL_DRY_RUN_DIR`` instead of a printer.
* ``cups``: ZPL goes to the stock's raw queue on the CUPS server ``LABEL_CUPS_SERVER`` (the
  host, ``host.docker.internal:631`` from the container) with ``lp -o raw``; CUPS queues the
  job and answers its id (LP5). The map (a PDF) goes to the Epson's driver queue ``epson``
  on the same server (LABEL_PRINTING_DELTA D36); labels never do (D8).

Every job writes one ``labels.print`` or ``labels.map.print`` log line; there is no table (D14).
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from ..config import get_config_value
from ..domain.labels.model import LabelStock

logger = logging.getLogger("backend.services.label_print")

OFF, DRY_RUN, CUPS = "off", "dry_run", "cups"
MODES = (OFF, DRY_RUN, CUPS)
DEFAULT_CUPS_SERVER = "host.docker.internal:631"
TIMEOUT_SECONDS = 15
MAP_QUEUE = "epson"  # the Epson L120's driver queue (LABEL_PRINTING_FINDINGS)
_JOB_ID = re.compile(r"request id is (\S+)")

Mode = Literal["off", "dry_run", "cups"]


class PrintingOff(RuntimeError):
    """``LABEL_PRINT`` is off."""


class PrintFailed(RuntimeError):
    """CUPS refused the job or couldn't be reached; the message says why."""


@dataclass(frozen=True)
class PrintResult:
    mode: Mode
    job_id: str


def print_mode() -> Mode:
    value = (get_config_value("LABEL_PRINT") or OFF).strip().lower()
    if value not in MODES:
        logger.error(
            "label_print_mode_invalid",
            extra={"event": "labels.print.mode_invalid", "value": value[:20]},
        )
        return OFF
    return value  # type: ignore[return-value]


def cups_server() -> str:
    return (get_config_value("LABEL_CUPS_SERVER") or DEFAULT_CUPS_SERVER).strip()


def dry_run_dir() -> Path:
    return Path(get_config_value("LABEL_DRY_RUN_DIR") or "data/labels")


async def _run(args: list[str], stdin: bytes | None = None) -> tuple[int, str, str]:
    """Run a CUPS client command; ``(returncode, stdout, stderr)``."""
    try:
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise PrintFailed(f"{args[0]} is not installed in this image") from exc
    try:
        out, err = await asyncio.wait_for(proc.communicate(stdin), TIMEOUT_SECONDS)
    except TimeoutError as exc:
        proc.kill()
        await proc.wait()
        raise PrintFailed(f"CUPS at {cups_server()} did not answer in {TIMEOUT_SECONDS} s") from exc
    return proc.returncode or 0, out.decode(errors="replace"), err.decode(errors="replace")


async def _submit(
    body: bytes, queue: str, suffix: str, title: str, options: list[str]
) -> PrintResult:
    """Queue ``body`` on CUPS, or write it in dry run."""
    mode = print_mode()
    if mode == OFF:
        raise PrintingOff("printing is off (LABEL_PRINT)")
    if mode == DRY_RUN:
        directory = dry_run_dir()
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        path = directory / f"{stamp}-{queue}.{suffix}"
        path.write_bytes(body)
        return PrintResult(mode, f"dry-run:{path.name}")
    code, out, err = await _run(
        ["lp", "-h", cups_server(), "-d", queue, *options, "-t", title], body
    )
    match = _JOB_ID.search(out)
    if code != 0 or not match:
        message = (err or out).strip().splitlines()[-1:] or ["no answer"]
        logger.warning(
            "label_print_failed",
            extra={"event": "labels.print.failed", "queue": queue, "error": message[0][:200]},
        )
        raise PrintFailed(f"CUPS refused the job on {queue}: {message[0][:200]}")
    return PrintResult(mode, match.group(1))


async def send(
    zpl: bytes,
    stock: LabelStock,
    *,
    actor: str,
    kind: str,
    layout: str,
    subjects: list[str],
    labels: int,
) -> PrintResult:
    """Print ``zpl`` on ``stock``'s printer, or write it in dry run; logs the job."""
    result = await _submit(zpl, stock.queue, "zpl", f"labels {kind}", ["-o", "raw"])
    logger.info(
        "label_print",
        extra={
            "event": "labels.print",
            "actor": actor,
            "mode": result.mode,
            "kind": kind,
            "layout": layout,
            "stock": stock.id,
            "queue": stock.queue,
            "subjects": subjects[:50],
            "labels": labels,
            "job_id": result.job_id,
        },
    )
    return result


async def send_map(pdf: bytes, pages: str, *, copies: int, actor: str) -> PrintResult:
    """Print ``pages`` (a CUPS page range) of the A4 warehouse map on the Epson, at true size."""
    options = ["-n", str(copies), "-o", "media=A4", "-o", "print-scaling=none"]
    options += ["-o", f"page-ranges={pages}"]
    result = await _submit(pdf, MAP_QUEUE, "pdf", "denah gudang", options)
    logger.info(
        "label_map_print",
        extra={
            "event": "labels.map.print",
            "actor": actor,
            "mode": result.mode,
            "queue": MAP_QUEUE,
            "pages": pages,
            "copies": copies,
            "job_id": result.job_id,
        },
    )
    return result


@dataclass(frozen=True)
class QueueState:
    queue: str
    state: str  # idle, printing, disabled, unknown
    detail: str


async def queue_state(queue: str) -> QueueState:
    """What ``lpstat`` says about a queue; ``unknown`` when CUPS can't be asked."""
    if print_mode() != CUPS:
        return QueueState(queue, "unknown", f"printing is {print_mode()}")
    try:
        code, out, err = await _run(["lpstat", "-h", cups_server(), "-p", queue])
    except PrintFailed as exc:
        return QueueState(queue, "unknown", str(exc))
    text = (out or err).strip()
    if code != 0:
        return QueueState(queue, "unknown", text.splitlines()[-1][:200] if text else "no answer")
    lowered = text.lower()
    state = (
        "disabled"
        if "disabled" in lowered
        else "printing"
        if "now printing" in lowered
        else "idle"
        if "idle" in lowered
        else "unknown"
    )
    return QueueState(queue, state, text.splitlines()[0][:200] if text else "")
