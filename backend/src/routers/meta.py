"""``GET /meta`` (IMPLEMENTATION_PLAN T4.7, delta A-5/A-5a): public, non-sensitive build facts
so frontends can adapt (KNOWN_LIMITATIONS #3). No secrets, hostnames or user data."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .. import config
from ..services import order_times

router = APIRouter(tags=["meta"])


class ContractRange(BaseModel):
    min: int
    max: int


class MetaResponse(BaseModel):
    server_version: str = Field(
        description="Backend release version (SemVer). Not the contract: see client_contract."
    )
    api_version: str = Field(
        deprecated=True,
        description=(
            "The same value as server_version, kept as a permanent alias (scanner app 3.0.0 "
            "requires it). Read server_version."
        ),
    )
    client_contract: ContractRange
    app_env: str
    stock_location_mode: str
    features: dict[str, bool]
    order_day_cutoff: str = Field(
        "17:00",
        description="`ORDER_DAY_CUTOFF` as HH:MM, business time (T19.3): an order ready at or "
        "after it is worked on the next day (`after_cutoff` on an order).",
    )


@router.get(
    "/meta",
    response_model=MetaResponse,
    summary="Server metadata",
    description=(
        "Public. Server version, supported operator-client contract range, environment, stock "
        "location mode and feature flags. Contains no secrets or hostnames."
    ),
)
def get_meta() -> MetaResponse:
    return MetaResponse(
        server_version=config.SERVER_VERSION,
        api_version=config.SERVER_VERSION,
        client_contract=ContractRange(
            min=config.CLIENT_CONTRACT_MIN, max=config.CLIENT_CONTRACT_MAX
        ),
        app_env=config.APP_ENV,
        stock_location_mode=config.stock_location_mode(),
        order_day_cutoff=order_times.ORDER_DAY_CUTOFF.strftime("%H:%M"),
        features={
            # Registration left with v1 (T21.1); the key stays, contract v2 only grows.
            "self_registration": False,
            "pick_stock_restore": True,
            "utc_datetimes": True,
            "strict_stock": config.strict_stock(),
            # T10.7: the `lang` claim and PUT /v2/me/language (P-43).
            "worker_language": True,
            # T13.6: the operator app may draw the map in the Finder tray (P-91).
            "warehouse_map": config.warehouse_map(),
        },
    )
