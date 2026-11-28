"""FastAPI application factory with lifespan artifact loading."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from geomine_api.errors import register_exception_handlers
from geomine_api.routers.core import router
from geomine_api.settings import APISettings
from geomine_api.store import ArtifactStore


def create_app(settings: APISettings | None = None) -> FastAPI:
    """Create and configure the GeoMine FastAPI application."""
    cfg = settings or APISettings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.store = ArtifactStore(
            artifacts_dir=cfg.artifacts_dir,
            config_dir=cfg.config_dir,
            data_dir=cfg.data_dir,
        )
        yield

    app = FastAPI(
        title="GeoMine API",
        version="0.1.0",
        description="Mineral prospectivity REST API for Tennant Creek - Mount Isa IOCG.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)
    app.include_router(router)
    if cfg.static_dir is not None and cfg.static_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(cfg.static_dir), html=True), name="static")
    return app


app = create_app()
