import logging
from fastapi import APIRouter, Depends

from ..models import MessageResponse, User
from ..dependencies import require_admin
from ..services.managers import cache_mgr

logger = logging.getLogger("backend.routers.shopee")

router = APIRouter(prefix="/shopee", tags=["Shopee"])


@router.post(
    "/reset-cache-state",
    response_model=MessageResponse,
    summary="Reset Shopee synchronization state",
    description="Admin-only recovery action that clears the token-fatal circuit state and invalidates the local cache.",
    responses={403: {"description": "Admin scope required"}},
)
async def reset_shopee_cache_state(
    current_user: User = Depends(require_admin),
):

    logger.warning(f"Admin {current_user.username} resetting Shopee cache state")
    cache_mgr.set_token_fatal(False)
    cache_mgr.invalidate()
    return {"message": "Shopee cache state reset successfully"}
