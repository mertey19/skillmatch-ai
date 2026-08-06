"""Aggregation of every versioned route module.

Keeping the assembly in one place means ``app/main.py`` mounts a single router
under the configured prefix, and the prefix therefore appears exactly once in
the codebase.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.routes import analyses, demo, health, reports

__all__ = ["api_router"]

api_router = APIRouter()

# The order is the order the endpoints appear in the generated OpenAPI
# document, not a routing precedence: no two paths below overlap.
api_router.include_router(health.router)
api_router.include_router(analyses.router)
api_router.include_router(reports.router)
api_router.include_router(demo.router)
