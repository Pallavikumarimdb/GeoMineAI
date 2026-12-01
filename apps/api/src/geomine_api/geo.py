"""Coordinate transformation helpers between EPSG:4326 (WGS84) and EPSG:3577.

Note: Input lat/lon is treated as GDA94 = WGS84 (< 2 m datum difference,
negligible compared to 2 km grid cells).
"""

from __future__ import annotations

from pyproj import Transformer

_TO_METRIC = Transformer.from_crs("EPSG:4326", "EPSG:3577", always_xy=True)


def lonlat_to_metric(lon: float, lat: float) -> tuple[float, float]:
    """Transform (lon, lat) in EPSG:4326 to (x_m, y_m) in EPSG:3577."""
    x, y = _TO_METRIC.transform(lon, lat)
    return float(x), float(y)
