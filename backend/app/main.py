"""FASHIONVERSE AI — FastAPI Application Entry Point."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import (
    admin,
    auth,
    catalog,
    commerce,
    health,
    integrations,
    jobs,
    media,
    outfit_creator,
    payments,
    profile,
    sellers,
    stylist,
    sustainability,
    url_import,
    virtual_studio,
)
from app.core.config import get_settings
from app.db.database import init_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="FASHIONVERSE AI API",
        description="Shop. Create. Visualize. Understand. Choose Sustainably.",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.exception_handler(Exception)
    async def unhandled_exception(_: Request, exc: Exception):
        if settings.debug:
            return JSONResponse(status_code=500, content={"detail": str(exc)})
        return JSONResponse(status_code=500, content={"detail": "Internal server error."})

    prefix = settings.api_v1_prefix
    app.include_router(health.router, prefix=prefix)
    app.include_router(auth.router, prefix=prefix)
    app.include_router(profile.router, prefix=prefix)
    app.include_router(catalog.router, prefix=prefix)
    app.include_router(url_import.router, prefix=prefix)
    app.include_router(stylist.router, prefix=prefix)
    app.include_router(outfit_creator.router, prefix=prefix)
    app.include_router(media.router, prefix=prefix)
    app.include_router(sustainability.router, prefix=prefix)
    app.include_router(virtual_studio.router, prefix=prefix)
    app.include_router(commerce.router, prefix=prefix)
    app.include_router(payments.router, prefix=prefix)
    app.include_router(sellers.router, prefix=prefix)
    app.include_router(admin.router, prefix=prefix)
    app.include_router(integrations.router, prefix=prefix)
    app.include_router(jobs.router, prefix=prefix)

    @app.get("/")
    def root():
        return {
            "app": "FASHIONVERSE AI",
            "tagline": "Shop. Create. Visualize. Understand. Choose Sustainably.",
            "docs": "/docs",
            "health": f"{prefix}/health",
        }

    return app


app = create_app()
