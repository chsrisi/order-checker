"""Item, carton and location labels (IMPLEMENTATION_PLAN T22.3, P-311): the console's Labels
page. Every route needs ``labels.print`` (admins and devs, LABEL_PRINTING_DELTA D12)."""

from typing import List

from fastapi import APIRouter, Depends, Response
from fastapi.concurrency import run_in_threadpool

from ..models import (
    LabelConfigResponse,
    LabelJob,
    LabelLocation,
    LabelPreviewResponse,
    LabelPrintRequest,
    LabelPrintResponse,
    LabelQueue,
    LabelRenderRequest,
    MapPrintRequest,
    MapPrintResponse,
    User,
)
from ..permissions import Perm
from ..services import label_service
from ..services.auth_service import require

labels_router = APIRouter(prefix="/labels", tags=["labels"])

_print = require(Perm.LABELS_PRINT)
_ERRORS = "400 `labels_bad_request` (unknown layout, field or payload; nothing to draw; too many)."


@labels_router.get(
    "/config",
    response_model=LabelConfigResponse,
    summary="Label types, layouts and stocks",
    description="The shipped configuration (`backend/src/domain/labels/*.json`) and whether printing "
    "is `off`, `dry_run` or `cups` (`LABEL_PRINT`).",
)
def label_config(current_user: User = Depends(_print)):
    return label_service.config_view()


@labels_router.get(
    "/locations",
    response_model=List[LabelLocation],
    summary="Locations for location labels",
    description="Every distinct `warehouse.stocks.location`, with the cluster label from the "
    "warehouse layout when it maps one (LABEL_PRINTING_DELTA D13), and the map's locations that "
    "hold no stock yet (`skus` 0, D38).",
)
def label_locations(current_user: User = Depends(_print)):
    return label_service.locations()


@labels_router.post(
    "/preview",
    response_model=LabelPreviewResponse,
    summary="Preview a label job",
    description="One SVG per row of labels, true size, and per entry its warnings (text cut) "
    "and errors (unknown SKU, a value a code can't carry, a code that doesn't fit). An edited "
    "layout or stock applies to this preview only. " + _ERRORS,
)
def label_preview(job: LabelJob, current_user: User = Depends(_print)):
    return label_service.preview(job)


@labels_router.post(
    "/render",
    summary="Download a label job as PDF or ZPL",
    description="PDF: one page per row of labels. ZPL: as it would print. 422 `labels_invalid` "
    "when an entry has an error. " + _ERRORS,
    responses={
        200: {
            "content": {"application/pdf": {}, "text/plain": {}},
            "description": "The file, as an attachment.",
        }
    },
)
def label_render(body: LabelRenderRequest, current_user: User = Depends(_print)):
    data, media_type, name = label_service.render(body, body.format)
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@labels_router.post(
    "/print",
    response_model=LabelPrintResponse,
    summary="Print a label job",
    description="ZPL to the layout's stock queue on the host's CUPS, or a file in dry run "
    "(`LABEL_PRINT`); answers the CUPS job id. Logged as `labels.print` (D14). 409 "
    "`printing_off`; 422 `labels_invalid`; 502 `print_failed` (CUPS refused or can't be "
    "reached). " + _ERRORS,
)
async def label_print(body: LabelPrintRequest, current_user: User = Depends(_print)):
    built = await run_in_threadpool(label_service.build, body)
    result = await label_service.print_job(built, body.copies, current_user.username)
    return {"mode": result.mode, "job_id": result.job_id, "labels": len(built.labels) * body.copies}


@labels_router.get(
    "/queues",
    response_model=List[LabelQueue],
    summary="Label printer queues",
    description="What CUPS says about each stock's queue and the A4 map's (`map`) (`lpstat`); `unknown` while printing "
    "isn't `cups` or CUPS can't be reached.",
)
async def label_queues(current_user: User = Depends(_print)):
    return await label_service.queues()


@labels_router.get(
    "/map",
    summary="The printable warehouse map",
    description="The A4 PDF: page 1 for the left wall, page 2 for the right wall "
    "(LABEL_PRINTING_DELTA D36). 404 `map_missing`.",
    response_class=Response,
    responses={
        200: {"content": {"application/pdf": {}}, "description": "The file, as an attachment."}
    },
)
def warehouse_map(current_user: User = Depends(_print)):
    return Response(
        content=label_service.map_pdf(),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="denah-gudang-a4.pdf"'},
    )


@labels_router.post(
    "/map/print",
    response_model=MapPrintResponse,
    summary="Print the warehouse map",
    description="The A4 map on the Epson's queue (`epson`) at true size, or a file in dry run "
    "(`LABEL_PRINT`). Logged as `labels.map.print`. 404 `map_missing`; 409 `printing_off`; 502 "
    "`print_failed`.",
)
async def print_warehouse_map(body: MapPrintRequest, current_user: User = Depends(_print)):
    return await label_service.print_map(body.wall, body.copies, current_user.username)
