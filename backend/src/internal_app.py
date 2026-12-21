"""The internal app for sister services (IMPLEMENTATION_PLAN T24.3, UNIFIED_LOGIN_SPEC F1,
UNIFIED_LOGIN_DELTA U2, P-335).

Run as its own process, in its own container (``oc-internal`` in ``compose.sister.yaml``)::

    uvicorn src.internal_app:app --host 0.0.0.0 --port 8001

It serves only ``/internal/*`` and ``/healthz``, on the ``sister-internal`` network: never on the
tunnel, never on a published port. It runs **no background task** (no key rotation, sync or
sweeper: the main app owns those) and builds none of the main app's singletons, so it never
touches ``data/keys``. It shares the database and Redis with the main app, which is all the two
need to agree: sessions are rows, handoff codes are Redis keys.
"""

import logging
from contextlib import asynccontextmanager

from dotenv import find_dotenv, load_dotenv
from fastapi import FastAPI

from .config import SERVER_VERSION
from .exceptions import (
    CodedHTTPException,
    DomainException,
    coded_http_exception_handler,
    domain_exception_handler,
)
from .logging_config import configure_logging
from .routers.internal import auth as internal_auth
from .services.redis_service import redis_mgr
from .settings_guard import enforce_internal_startup_rules

load_dotenv(find_dotenv())
configure_logging()
logger = logging.getLogger("backend.internal")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("internal_app_starting", extra={"event": "internal.start"})
    enforce_internal_startup_rules()
    yield
    await redis_mgr.close()
    logger.info("internal_app_stopped", extra={"event": "internal.stop"})


app = FastAPI(
    title="Bakingholic Order Checker internal API",
    summary="Sister services only: the routers login handoff and session checks.",
    version=SERVER_VERSION,
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.add_exception_handler(DomainException, domain_exception_handler)
app.add_exception_handler(CodedHTTPException, coded_http_exception_handler)
app.include_router(internal_auth.router)


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"status": "ok"}
