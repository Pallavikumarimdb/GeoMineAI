"""Esri File Geodatabase (.gdb) layer discovery and metadata readers."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import pyogrio
import rasterio


@dataclass
class LayerMetadata:
    """Standardized metadata for a single GDB layer (raster, vector, or table)."""

    name: str
    kind: str  # "raster", "vector", "table", or "unknown"
    geometry_type: str | None = None
    crs: str | None = None
    extent: list[float] | None = None  # [minx, miny, maxx, maxy]
    resolution: list[float] | None = None  # [xres, yres] for raster
    row_count: int | None = None
    shape: list[int] | None = None  # [height, width] for raster
    fields: dict[str, str] | None = None
    nodata: float | int | str | None = None
    status: str = "ok"
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def list_gdb_raster_subdatasets(gdb_path: Path) -> list[str]:
    """Return GDAL subdataset strings for rasters inside an Esri FileGDB."""
    try:
        with rasterio.open(str(gdb_path)) as src:
            return list(src.subdatasets)
    except Exception:
        return []


def inspect_raster_subdataset(subdataset: str) -> LayerMetadata:
    """Inspect a single raster subdataset (`OpenFileGDB:<path>:<name>`)."""
    name = subdataset.split(":")[-1]
    try:
        with rasterio.open(subdataset) as src:
            bounds = src.bounds
            res = src.res
            crs_str = src.crs.to_string() if src.crs else None
            return LayerMetadata(
                name=name,
                kind="raster",
                crs=crs_str,
                extent=[
                    float(bounds.left),
                    float(bounds.bottom),
                    float(bounds.right),
                    float(bounds.top),
                ],
                resolution=[float(res[0]), float(res[1])],
                shape=[int(src.height), int(src.width)],
                fields={"band_1": str(src.dtypes[0])} if src.dtypes else None,
                nodata=src.nodata,
                status="ok",
            )
    except Exception as exc:
        return LayerMetadata(
            name=name,
            kind="raster",
            status="error",
            error=f"rasterio.open failed: {exc}",
        )


def inspect_vector_layer(gdb_path: Path, layer_name: str, geom_type: str | None) -> LayerMetadata:
    """Inspect a single vector or non-spatial table layer via pyogrio."""
    try:
        info = pyogrio.read_info(gdb_path, layer=layer_name)
        fields_arr = info.get("fields", [])
        dtypes_arr = info.get("dtypes", [])
        fields = {str(k): str(v) for k, v in zip(fields_arr, dtypes_arr, strict=False)}
        bounds = info.get("total_bounds")
        extent = [float(x) for x in bounds] if bounds is not None else None
        kind = "vector" if geom_type else "table"
        return LayerMetadata(
            name=layer_name,
            kind=kind,
            geometry_type=str(geom_type) if geom_type else None,
            crs=info.get("crs"),
            extent=extent,
            row_count=int(info["features"]) if info.get("features") is not None else None,
            fields=fields,
            status="ok",
        )
    except Exception as exc:
        return LayerMetadata(
            name=layer_name,
            kind="vector" if geom_type else "table",
            geometry_type=str(geom_type) if geom_type else None,
            status="error",
            error=f"pyogrio.read_info failed: {exc}",
        )


def inspect_all_gdb_layers(gdb_path: Path) -> list[LayerMetadata]:
    """Inspect every vector, table, and raster layer in `gdb_path`."""
    layers: list[LayerMetadata] = []
    seen_names: set[str] = set()

    # 1. Vector & table layers via pyogrio
    try:
        vec_layers = pyogrio.list_layers(gdb_path)
        for name, geom_type in vec_layers:
            meta = inspect_vector_layer(gdb_path, str(name), geom_type)
            layers.append(meta)
            seen_names.add(str(name))
    except Exception as exc:
        layers.append(
            LayerMetadata(
                name="<pyogrio.list_layers>",
                kind="unknown",
                status="error",
                error=f"Failed to list vector layers: {exc}",
            )
        )

    # 2. Raster layers via rasterio OpenFileGDB subdatasets
    subdatasets = list_gdb_raster_subdatasets(gdb_path)
    for sub in subdatasets:
        meta = inspect_raster_subdataset(sub)
        if meta.name not in seen_names:
            layers.append(meta)
            seen_names.add(meta.name)

    return layers
