"""Label jobs for the console (IMPLEMENTATION_PLAN T22.3; LABEL_PRINTING_DELTA D2-D14, D19).

A job names a layout, a payload and the items or locations; this module fills each label's
values from the item master or the stored locations, builds the labels once, and hands them to
a renderer (:mod:`labels`) or the printer (:mod:`services.label_print`).
"""

from __future__ import annotations

from collections.abc import Awaitable
from dataclasses import dataclass
from datetime import date

from ..exceptions import DomainException
from ..timezone import business_time
from ..domain.labels import config as label_config
from ..domain.labels import data as label_data
from ..domain.labels import layout as label_layout
from ..domain.labels import pdf, svg, zpl
from ..domain.layout_data import norm
from ..domain.labels.model import FIELDS, LabelType, LabelLayout, LabelStock
from ..models import LabelJob, LabelResult
from . import label_print, layout_service, queries

MAX_LABELS = 1000


def _bad(detail: str) -> DomainException:
    return DomainException(
        status_code=400, detail=detail, code="labels_bad_request", params={"reason": detail}
    )


@dataclass
class BuiltJob:
    kind: str
    layout: LabelLayout
    stock: LabelStock  # what the labels are drawn on (the edited copy, if any)
    print_stock: LabelStock  # the same, with the configured queue
    label_type: LabelType
    payload: str
    labels: list[label_layout.Label]
    subjects: list[str]
    results: list[LabelResult]

    @property
    def ok(self) -> bool:
        return all(not r.errors for r in self.results)

    @property
    def rows(self) -> list[label_layout.Row]:
        return label_layout.rows(self.labels, self.stock, self.label_type.odd)


def _payload(label_type: LabelType, requested: str | None) -> str:
    if not requested:
        return label_type.payload
    if requested in label_type.presets:
        return label_type.presets[requested]
    try:
        LabelType(kind=label_type.kind, name=label_type.name, payload=requested)
    except ValueError as exc:
        raise _bad(f"payload {requested!r}: {exc}") from exc
    return requested


_MONTHS = ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")


def printed_date(day: date | None = None) -> str:
    """Today in business time, the Indonesian way: ``19 Des 2026`` (LABEL_PRINTING_DELTA D28)."""
    day = day or business_time().date()
    return f"{day.day} {_MONTHS[day.month - 1]} {day.year}"


def _values(kind: str, values: dict[str, str | None]) -> dict[str, str | None]:
    unknown = sorted(set(values) - set(FIELDS[kind]))
    if unknown:
        raise _bad(f"unknown value(s) for a {kind} label: {', '.join(unknown)}")
    return values


def build(job: LabelJob) -> BuiltJob:
    cfg = label_config.current()
    try:
        layout = job.layout_override or cfg.layout(job.layout)
        if layout.kind != job.kind:
            raise ValueError(f"layout {layout.id} is for {layout.kind} labels, not {job.kind}")
        configured = cfg.stock(layout.stock)
        stock = job.stock_override or configured
        if stock.id != configured.id:
            raise ValueError(f"the edited stock must keep the id {configured.id}")
        layout.check(stock)
    except ValueError as exc:
        raise _bad(str(exc)) from exc
    label_type = cfg.type(job.kind)
    payload = _payload(label_type, job.payload)

    entries = job.locations if job.kind == "location" else job.items
    if not entries:
        raise _bad("nothing to draw: add items or locations")
    if sum(e.count for e in entries) > MAX_LABELS:
        raise _bad(f"at most {MAX_LABELS} labels per job")

    labels: list[label_layout.Label] = []
    subjects: list[str] = []
    results: list[LabelResult] = []
    if job.kind == "location":
        label_of = layout_service.label_lookup()
        for entry in job.locations:
            location = label_data.clean(entry.location)
            fields = {"location": location, "cluster": label_data.clean(label_of(location))}
            fields.update(
                {k: label_data.clean(v) for k, v in _values("location", entry.values).items()}
            )
            label = label_layout.build(layout, label_type, fields, payload)
            labels += [label] * entry.count
            subjects.append(location)
            results.append(
                LabelResult(subject=location, warnings=label.warnings, errors=label.errors)
            )
    else:
        found = queries.label_items(e.sku for e in job.items)
        label_of = layout_service.label_lookup()
        printed = printed_date()
        for entry in job.items:
            values = _values(job.kind, entry.values)
            item = found.get(entry.sku)
            if item is None:
                results.append(LabelResult(subject=entry.sku, warnings=[], errors=["unknown SKU"]))
                continue
            # Names on the warehouse map for the item's locations (or the one typed on the page).
            location = values.get("location") or item.get("location") or ""
            codes = label_data.location_codes(location)
            item = {**item, "location_names": {c: label_of(c) for c in codes}}
            fields = label_data.item_fields(item, job.kind, {"date": printed, **values})
            label = label_layout.build(layout, label_type, fields, payload)
            labels += [label] * entry.count
            subjects.append(fields["sku"])
            results.append(
                LabelResult(
                    subject=fields["sku"],
                    warnings=label.warnings,
                    errors=label.errors,
                    saved_note=label_data.clean(item.get("label_note")) or None,
                )
            )

    return BuiltJob(
        kind=job.kind,
        layout=layout,
        stock=stock,
        print_stock=stock.model_copy(update={"queue": configured.queue}),
        label_type=label_type,
        payload=payload,
        labels=labels,
        subjects=subjects,
        results=results,
    )


def preview(job: LabelJob) -> dict:
    built = build(job)
    stock = built.stock
    return {
        "rows": [svg.render_row(row, stock) for row in built.rows],
        "row_w": stock.row_w,
        "label_w": stock.label_w,
        "label_h": stock.label_h,
        "columns": stock.columns,
        "column_gap": stock.column_gap,
        "left_offset": stock.left_offset,
        "labels": len(built.labels),
        "results": built.results,
        "payload": built.payload,
        "ok": built.ok,
    }


def _require_ok(built: BuiltJob) -> None:
    if not built.ok:
        problems = [f"{r.subject}: {e}" for r in built.results for e in r.errors]
        reason = "; ".join(problems[:10])
        raise DomainException(
            status_code=422,
            detail="Some labels can't be drawn: " + reason,
            code="labels_invalid",
            params={"reason": reason},
        )


def render(job: LabelJob, fmt: str) -> tuple[bytes, str, str]:
    """``(body, media type, file name)``."""
    built = build(job)
    _require_ok(built)
    name = f"labels-{built.kind}-{built.layout.id}"
    if fmt == "pdf":
        return pdf.render(built.rows, built.stock), "application/pdf", f"{name}.pdf"
    return zpl.render(built.rows, built.stock), "text/plain; charset=utf-8", f"{name}.zpl"


async def print_job(built: BuiltJob, copies: int, actor: str) -> label_print.PrintResult:
    _require_ok(built)
    body = zpl.render(built.rows, built.print_stock, copies)
    return await _printed(
        label_print.send(
            body,
            built.print_stock,
            actor=actor,
            kind=built.kind,
            layout=built.layout.id,
            subjects=built.subjects,
            labels=len(built.labels) * copies,
        )
    )


async def _printed(job: Awaitable[label_print.PrintResult]) -> label_print.PrintResult:
    """The job's result, with the print errors as coded answers."""
    try:
        return await job
    except label_print.PrintingOff as exc:
        raise DomainException(status_code=409, detail=str(exc), code="printing_off") from exc
    except label_print.PrintFailed as exc:
        raise DomainException(
            status_code=502, detail=str(exc), code="print_failed", params={"reason": str(exc)}
        ) from exc


def locations() -> list[dict]:
    """The stored locations (D13), and the map's that hold nothing yet, so a new layout's labels
    can be printed before the stock moves in (LABEL_PRINTING_DELTA D38)."""
    label_of = layout_service.label_lookup()
    found = dict(queries.stock_locations())
    known = {norm(loc) for loc in found}
    found |= {loc: 0 for loc in layout_service.map_locations() if norm(loc) not in known}
    return [
        {"location": loc, "cluster": label_of(loc), "skus": count}
        for loc, count in sorted(found.items())
    ]


# What each choice prints of the two-page map (page 1 left wall, page 2 right wall).
MAP_PAGES = {"left": "1", "right": "2", "both": "1-2"}


def map_pdf() -> bytes:
    try:
        return layout_service.map_pdf()
    except layout_service.LayoutMissing as exc:
        raise DomainException(404, "No printable warehouse map installed", "map_missing") from exc


async def print_map(wall: str, copies: int, actor: str) -> dict:
    pages = MAP_PAGES[wall]
    result = await _printed(label_print.send_map(map_pdf(), pages, copies=copies, actor=actor))
    return {
        "mode": result.mode,
        "job_id": result.job_id,
        "pages": (2 if wall == "both" else 1) * copies,
    }


def config_view() -> dict:
    cfg = label_config.current()
    return {
        "types": list(cfg.types.values()),
        "layouts": list(cfg.layouts.values()),
        "stocks": list(cfg.stocks.values()),
        "fields": {k: list(v) for k, v in FIELDS.items()},
        "printing": label_print.print_mode(),
    }


async def queues() -> list[dict]:
    out = []
    printers = [(stock.id, stock.queue) for stock in label_config.current().stocks.values()]
    for name, queue in [*printers, ("map", label_print.MAP_QUEUE)]:
        state = await label_print.queue_state(queue)
        out.append(
            {"stock": name, "queue": state.queue, "state": state.state, "detail": state.detail}
        )
    return out
