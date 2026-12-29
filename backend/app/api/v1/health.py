"""Health & system capability endpoints."""

from fastapi import APIRouter

from app.core.config import get_settings
from app.schemas.common import HealthStatus

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthStatus)
def health_check() -> HealthStatus:
    settings = get_settings()
    return HealthStatus(
        status="healthy",
        app=settings.app_name,
        environment=settings.app_env,
        database_mode=settings.database_mode,
        integrations=settings.integration_status,
        unresolved_requirements=[
            "Term 'morphisms' requires user clarification before designing any related subsystem."
        ],
    )
