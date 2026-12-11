"""v2-only: the warehouse layout and the trial events (IMPLEMENTATION_PLAN T13.6, P-87, P-88).

``GET /v2/layout`` is not version-gated, like ``/v2/meta``: the console reads it too, for
location labels (V2_STOCK_DELTA MQ11d), and the console has no app version.
"""

from __future__ import annotations

import json
import logging
from typing import Annotated, Literal, Optional, Union

from fastapi import APIRouter, Depends, Header, Response
from pydantic import BaseModel, Field, field_validator

from ...exceptions import DomainException
from ...services import layout_service
from ...services.auth_service import Principal, get_current_principal
from . import GATE_RESPONSES, require_client_version

logger = logging.getLogger("backend.routers.v2.layout")

router = APIRouter(prefix="/v2", tags=["v2 · warehouse map"])

EVENT_NAMES = (
    "finder_tray_opened",
    "map_floor_switched",
    "cluster_tapped",
    "full_map_opened",
    "record_location_tapped",
    "bin_lookup",
)
MAX_PROPS = 8

Scalar = Union[str, int, float, bool, None]


class ClientEvent(BaseModel):
    """One trial event (S6): a name from a fixed list and a few plain values."""

    name: Literal[EVENT_NAMES]  # ty: ignore[invalid-type-form]  # Literal built from the EVENT_NAMES tuple
    props: dict[Annotated[str, Field(max_length=40)], Scalar] = Field(default_factory=dict)

    @field_validator("props")
    @classmethod
    def _few_short(cls, props: dict) -> dict:
        if len(props) > MAX_PROPS:
            raise ValueError(f"at most {MAX_PROPS} props")
        if any(isinstance(v, str) and len(v) > 100 for v in props.values()):
            raise ValueError("prop values are at most 100 characters")
        return props


@router.get(
    "/layout",
    summary="Warehouse layout",
    description=(
        "The warehouse floors (schema v2: clusters, landmarks, floor; outlines) with each "
        "cluster's `locations` and readable `label` merged in. Any logged-in worker or admin; "
        "not version-gated. Send the last `ETag` as `If-None-Match` to get 304 when unchanged."
    ),
    responses={
        200: {"description": "The layout (JSON)", "content": {"application/json": {}}},
        304: {"description": "Unchanged since the given ETag"},
        404: {"description": "No layout installed (`layout_missing`)"},
        503: {"description": "The layout files break a rule (`layout_invalid`); see the log"},
    },
)
def get_layout(
    principal: Principal = Depends(get_current_principal),
    if_none_match: Optional[str] = Header(None, alias="If-None-Match"),
):
    try:
        served = layout_service.current()
    except layout_service.LayoutMissing:
        raise DomainException(404, "No warehouse layout installed", "layout_missing")
    except layout_service.LayoutInvalid:
        raise DomainException(503, "The warehouse layout is invalid", "layout_invalid")
    headers = {"ETag": served.etag, "Cache-Control": "no-cache"}
    if if_none_match and served.etag in (t.strip() for t in if_none_match.split(",")):
        return Response(status_code=304, headers=headers)
    return Response(content=served.body, media_type="application/json", headers=headers)


class EventRecorded(BaseModel):
    recorded: bool = True


@router.post(
    "/events",
    response_model=EventRecorded,
    summary="Record a trial event",
    description=(
        "Logs one event of the warehouse-map trial as a `client_event` log line with the user "
        "and session; nothing is stored in the database. Names: "
        + ", ".join(f"`{n}`" for n in EVENT_NAMES)
        + f". At most {MAX_PROPS} props, plain values."
    ),
    responses={**GATE_RESPONSES, 422: {"description": "Unknown name or too many props"}},
    dependencies=[Depends(require_client_version)],
)
def post_event(event: ClientEvent, principal: Principal = Depends(get_current_principal)):
    logger.info(
        "client_event %s",
        json.dumps(
            {
                "name": event.name,
                "user": principal.user.username,
                "sid": principal.sid,
                "props": event.props,
            },
            ensure_ascii=False,
            sort_keys=True,
        ),
    )
    return EventRecorded()
