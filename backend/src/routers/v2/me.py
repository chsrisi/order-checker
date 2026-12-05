"""The logged-in worker's own settings (v2 only; IMPLEMENTATION_PLAN T10.7, P-39). Not mirrored
from v1: contract v1 has no such operation and stays byte-identical."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ...dependencies import get_current_user
from ...models import LanguageUpdate, User, UserResponse
from ...services import auth_service
from . import GATE_RESPONSES, require_client_version

router = APIRouter(
    prefix="/v2/me",
    tags=["v2 · authentication"],
    dependencies=[Depends(require_client_version)],
)


@router.put(
    "/language",
    response_model=UserResponse,
    summary="Set your own language",
    description=(
        "`id` or `en`, from Device info (V2_LOCALIZATION_DELTA LQ17). The app applies it once "
        "this succeeds; it is in the `lang` claim from the next token pair on."
    ),
    responses={**GATE_RESPONSES, 401: {"description": "Invalid bearer token"}},
)
async def set_own_language(body: LanguageUpdate, current_user: User = Depends(get_current_user)):
    return await auth_service.set_language(current_user.username, body.language, client_only=False)
