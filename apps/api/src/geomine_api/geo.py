"""Coordinate transformation helpers between EPSG:4326 (WGS84) and EPSG:3577.

Note: Input lat/lon is treated as GDA94 = WGS84 (< 2 m datum difference,
negligible compared to 2 km grid cells).
"""

from __future__ import annotations

from pyproj import Transformer

_TO_METRIC = Transformer.from_crs("EPSG:4326", "EPSG:3577", always_xy=True)
_TO_WGS84 = Transformer.from_crs("EPSG:3577", "EPSG:4326", always_xy=True)


def lonlat_to_metric(lon: float, lat: float) -> tuple[float, float]:
    """Transform (lon, lat) in EPSG:4326 to (x_m, y_m) in EPSG:3577."""
    x, y = _TO_METRIC.transform(lon, lat)
    return float(x), float(y)


def metric_to_lonlat(x_m: float, y_m: float) -> tuple[float, float]:
    """Transform (x_m, y_m) in EPSG:3577 to (lon, lat) in EPSG:4326."""
    lon, lat = _TO_WGS84.transform(x_m, y_m)
    return float(lon), float(lat)
