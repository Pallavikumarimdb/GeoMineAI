"""Structured API error types, handlers, and coordinate validation."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class APIError(Exception):
    """Domain error serialized as ``{"error": {"code", "message", "hint"?}}``."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        hint: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.hint = hint


def _error_payload(code: str, message: str, hint: str | None = None) -> dict:
    err: dict[str, str] = {"code": code, "message": message}
    if hint:
        err["hint"] = hint
    return {"error": err}


def register_exception_handlers(app: FastAPI) -> None:
    """Attach consistent JSON error handlers to the FastAPI app."""

    @app.exception_handler(APIError)
    async def _api_error_handler(_req: Request, exc: APIError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(exc.code, exc.message, exc.hint),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error_handler(_req: Request, exc: RequestValidationError) -> JSONResponse:
        msgs = "; ".join(f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors())
        return JSONResponse(
            status_code=422,
            content=_error_payload("invalid_parameter", msgs),
        )


def validate_lonlat_in_bbox(
    lat: float,
    lon: float,
    bounds_wgs84: list[list[float]],
) -> None:
    """Raise 422 ``out_of_bounds`` with helpful hints for swapped or northern-hemisphere coords."""
    # Pad cell-center bounds by ~0.02 deg (~2 km) so edge cells are accepted
    pad = 0.02
    south, west = bounds_wgs84[0][0] - pad, bounds_wgs84[0][1] - pad
    north, east = bounds_wgs84[1][0] + pad, bounds_wgs84[1][1] + pad

    # Check swapped (lat, lon) first
    if west <= lat <= east and south <= lon <= north:
        raise APIError(
            422,
            "out_of_bounds",
            f"Coordinates (lat={lat}, lon={lon}) are outside the study area.",
            hint=f"Coordinates look swapped; try lat={lon}, lon={lat}.",
        )

    if lat > 0:
        raise APIError(
            422,
            "out_of_bounds",
            f"Latitude {lat} is outside the study area.",
            hint=(
                "the study area is in the southern hemisphere; latitudes are negative, e.g. -20.70"
            ),
        )

    if not (south <= lat <= north and west <= lon <= east):
        raise APIError(
            422,
            "out_of_bounds",
            f"Coordinates (lat={lat}, lon={lon}) are outside study area bounds "
            f"[{south:.2f}..{north:.2f} lat, {west:.2f}..{east:.2f} lon].",
        )
