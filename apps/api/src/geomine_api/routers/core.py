"""Core REST endpoints for the GeoMine prospectivity API."""

from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse

from geomine_api.errors import APIError
from geomine_api.schemas import (
    AskRequest,
    AskResponse,
    CellResponse,
    CompareRequest,
    CompareResponse,
    ExplainResponse,
    HealthResponse,
    LayersResponse,
    MetaResponse,
    PlacesResponse,
    TargetsResponse,
)
from geomine_api.services.prospectivity import (
    compare_regions,
    deposits_geojson,
    get_cell,
    get_explain,
    get_targets,
)
from geomine_api.store import ArtifactStore

router = APIRouter()


def _store(request: Request) -> ArtifactStore:
    return request.app.state.store


@router.get("/health", response_model=HealthResponse, tags=["system"])
def health(request: Request) -> HealthResponse:
    """Return API liveness, artifact readiness, loaded model versions, and uptime."""
    st = _store(request)
    versions = {m["id"]: m["version"] for m in st.meta.get("models", [])}
    return HealthResponse(
        status="ok",
        artifacts_loaded=True,
        model_versions=versions,
        uptime_s=round(time.monotonic() - st.started_at, 2),
    )


@router.get("/meta", response_model=MetaResponse, tags=["system"])
def meta(request: Request) -> MetaResponse:
    """Return grid geometry, data sources, licence, models, counts, validation, and limitations."""
    st = _store(request)
    m = st.meta
    return MetaResponse(
        grid=m["grid"],
        sources=[
            "Geoscience Australia IOCG Input Data & Prospectivity (130587)",
            "Geoscience Australia Australian Mineral Deposit Compilation (149917)",
        ],
        licence=m["licence"],
        models=m["models"],
        counts=m["counts"],
        validation=m["validation"],
        limitations=m["limitations"],
        generated_at=m["generated_at_utc"],
        config_hash=m["config_hash"],
    )


@router.get("/cell", response_model=CellResponse, tags=["prospectivity"])
def cell(
    request: Request,
    lat: float = Query(..., description="Latitude in WGS84 / GDA94 (negative in Australia)"),
    lon: float = Query(..., description="Longitude in WGS84 / GDA94"),
    model: str = Query(
        "baseline",
        description=(
            "Model id: 'baseline' (primary) or 'logreg' (an uncalibrated model index "
            "trained on positive-unlabelled data, NOT a probability)"
        ),
    ),
) -> CellResponse:
    """Look up prospectivity score and 4 component scores for a single lat/lon cell.

    Never returns Geoscience Australia (GA) comparison values.
    """
    return get_cell(_store(request), lat=lat, lon=lon, model=model)


@router.get("/explain", response_model=ExplainResponse, tags=["prospectivity"])
def explain(
    request: Request,
    lat: float = Query(..., description="Latitude in WGS84 / GDA94 (negative in Australia)"),
    lon: float = Query(..., description="Longitude in WGS84 / GDA94"),
    model: str = Query(
        "baseline",
        description=(
            "Model id: 'baseline' (primary) or 'logreg' (an uncalibrated model index "
            "trained on positive-unlabelled data, NOT a probability)"
        ),
    ),
) -> ExplainResponse:
    """Return full per-cell explanation: contributions, lifts, coverage, and GA comparison."""
    return get_explain(_store(request), lat=lat, lon=lon, model=model)


@router.get("/targets", response_model=TargetsResponse, tags=["prospectivity"])
def targets(
    request: Request,
    n: int = Query(10, ge=1, le=50, description="Maximum targets to return (1-50)"),
    min_km_from_known: float = Query(
        10.0, ge=0.0, le=200.0, description="Minimum distance from known IOCG deposits (km)"
    ),
    min_spacing_km: float = Query(
        20.0, ge=0.0, le=200.0, description="Minimum spacing between returned targets (km)"
    ),
    bbox: str | None = Query(None, description="Optional WGS84 bbox: minlon,minlat,maxlon,maxlat"),
    model: str = Query(
        "baseline",
        description=(
            "Model id: 'baseline' (primary) or 'logreg' (an uncalibrated model index "
            "trained on positive-unlabelled data, NOT a probability)"
        ),
    ),
    min_confidence: str = Query("any", description="Minimum confidence: any | medium | high"),
) -> TargetsResponse:
    """Return top non-overlapping exploration target cells matching spatial filters."""
    return get_targets(
        _store(request),
        n=n,
        min_km_from_known=min_km_from_known,
        min_spacing_km=min_spacing_km,
        bbox=bbox,
        model=model,
        min_confidence=min_confidence,
    )


@router.post("/compare", response_model=CompareResponse, tags=["prospectivity"])
def compare(request: Request, body: CompareRequest) -> CompareResponse:
    """Compare prospectivity statistics between two geographic regions (bbox or circle)."""
    return compare_regions(_store(request), body)


@router.get("/places", response_model=PlacesResponse, tags=["reference"])
def places(request: Request) -> PlacesResponse:
    """Return reference town centres in the study area."""
    return PlacesResponse(places=_store(request).places)


@router.get("/deposits", tags=["reference"])
def deposits(request: Request) -> dict[str, Any]:
    """Return known IOCG deposits as a GeoJSON FeatureCollection."""
    return deposits_geojson(_store(request))


@router.get("/layers", response_model=LayersResponse, tags=["layers"])
def list_layers(request: Request) -> LayersResponse:
    """List available EPSG:4326 PNG map overlays and their bounds/legend metadata."""
    return LayersResponse(layers=_store(request).layers)


@router.get("/layers/footprint.geojson", tags=["layers"])
def footprint_geojson(request: Request) -> dict[str, Any]:
    """Return the study-area footprint boundary as GeoJSON."""
    return _store(request).footprint_geojson


@router.get("/layers/{name}.png", tags=["layers"])
def layer_png(request: Request, name: str) -> FileResponse:
    """Serve a rendered EPSG:4326 PNG overlay with ETag from config_hash."""
    st = _store(request)
    valid_names = {lyr["name"] for lyr in st.layers}
    if name not in valid_names:
        raise APIError(404, "not_found", f"Layer '{name}' not found.")
    png_path = st.artifacts_dir / "layers" / f"{name}.png"
    if not png_path.exists():
        raise APIError(404, "not_found", f"Layer image '{name}.png' not found.")
    etag = f'"{st.meta["config_hash"]}-{name}"'
    return FileResponse(png_path, media_type="image/png", headers={"ETag": etag})


@router.post("/ask", response_model=AskResponse, tags=["analyst"])
def ask(_body: AskRequest) -> AskResponse:
    """Typed stub for the Phase 9 LLM mineral analyst (returns 503 until Phase 9)."""
    raise APIError(
        503,
        "analyst_unavailable",
        "The AI mineral analyst (/ask) is not enabled in Phase 7.",
        hint="Use /cell, /explain, /targets, /compare, and /meta directly.",
    )
