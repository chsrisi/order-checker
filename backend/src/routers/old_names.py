"""Old route names kept beside the new ones (IMPLEMENTATION_PLAN T18.3, P-283).

"Shopee" in a path used to mean any order. Every installed app still calls those paths, so they
answer exactly as the new ones do, until the v1 clean-up after v3.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.routing import APIRoute


def old_names(source: APIRouter, new: str, old: str) -> APIRouter:
    """A router serving ``source``'s routes with ``new`` in their path replaced by ``old``: same
    handlers, guards and answers. Include it wherever ``source`` is included."""
    router = APIRouter()
    for route in source.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith(new):
            continue
        router.add_api_route(
            old + route.path[len(new) :],
            route.endpoint,
            methods=sorted(route.methods or ()),
            response_model=route.response_model,
            status_code=route.status_code,
            summary=route.summary,
            description=f"Old name of `{route.path}`. {route.description}",
            responses=route.responses,
            tags=route.tags,
            dependencies=route.dependencies,
            name=f"old_{route.name}",
            deprecated=True,
        )
    return router
