"""Esri File Geodatabase (.gdb) and companion ZIP vector layer readers."""

from __future__ import annotations

import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pyogrio
import rasterio


@dataclass
class LayerMetadata:
    """Standardized metadata for a single GDB or shapefile layer."""

    name: str
    kind: str  # "raster", "vector", "table", or "unknown"
    source_gdb: str = ""
    geometry_type: str | None = None
    crs: str | None = None
    extent: list[float] | None = None  # [minx, miny, maxx, maxy]
    resolution: list[float] | None = None  # [xres, yres] for raster
    row_count: int | None = None
    shape: list[int] | None = None  # [height, width] for raster
    dtype: str | None = None
    value_range: list[float] | None = None
    pct_nodata: float | None = None
    pct_zero: float | None = None
    n_unique: int | None = None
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


def inspect_raster_subdataset(
    subdataset: str,
    source_gdb: str = "",
    compute_stats: bool = True,
) -> LayerMetadata:
    """Inspect a single raster subdataset (`OpenFileGDB:<path>:<name>`)."""
    name = subdataset.split(":")[-1]
    try:
        with rasterio.open(subdataset) as src:
            bounds = src.bounds
            res = src.res
            crs_str = src.crs.to_string() if src.crs else None
            dtype = str(src.dtypes[0]) if src.dtypes else None
            nd = src.nodata

            value_range: list[float] | None = None
            pct_nodata: float | None = None
            pct_zero: float | None = None
            n_unique: int | None = None

            if compute_stats:
                arr = src.read(1)
                total = arr.size
                if nd is not None and not (isinstance(nd, float) and np.isnan(nd)):
                    nd_mask = arr == nd
                elif np.issubdtype(arr.dtype, np.floating):
                    nd_mask = np.isnan(arr)
                else:
                    nd_mask = np.zeros(arr.shape, dtype=bool)
                valid = arr[~nd_mask]
                pct_nodata = round(100.0 * float(nd_mask.sum()) / total, 2)
                if valid.size > 0:
                    vmin = float(valid.min())
                    vmax = float(valid.max())
                    value_range = [vmin, vmax]
                    pct_zero = round(100.0 * float((valid == 0).sum()) / valid.size, 2)
                    if np.issubdtype(valid.dtype, np.integer) and vmin >= 0 and vmax <= 10000:
                        n_unique = int((np.bincount(valid) > 0).sum())
                    else:
                        n_unique = int(np.unique(valid).size)
                else:
                    n_unique = 0

            return LayerMetadata(
                name=name,
                kind="raster",
                source_gdb=source_gdb,
                crs=crs_str,
                extent=[
                    float(bounds.left),
                    float(bounds.bottom),
                    float(bounds.right),
                    float(bounds.top),
                ],
                resolution=[float(res[0]), float(res[1])],
                shape=[int(src.height), int(src.width)],
                dtype=dtype,
                value_range=value_range,
                pct_nodata=pct_nodata,
                pct_zero=pct_zero,
                n_unique=n_unique,
                fields={"band_1": dtype} if dtype else None,
                nodata=nd,
                status="ok",
            )
    except Exception as exc:
        return LayerMetadata(
            name=name,
            kind="raster",
            source_gdb=source_gdb,
            status="error",
            error=f"rasterio.open failed: {exc}",
        )


def inspect_vector_layer(
    gdb_path: Path,
    layer_name: str,
    geom_type: str | None,
    source_gdb: str = "",
) -> LayerMetadata:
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
            source_gdb=source_gdb,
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
            source_gdb=source_gdb,
            geometry_type=str(geom_type) if geom_type else None,
            status="error",
            error=f"pyogrio.read_info failed: {exc}",
        )


def inspect_zip_shapefiles(raw_dir: Path) -> list[LayerMetadata]:
    """Inspect any `.shp` files inside nested ZIPs (e.g. `IOCG_Prospectivity.zip`)."""
    results: list[LayerMetadata] = []
    for zpath in sorted(raw_dir.rglob("*.zip")):
        if zpath.name == "130587_00_1.zip":
            continue
        try:
            with zipfile.ZipFile(zpath) as zf:
                shps = [i.filename for i in zf.infolist() if i.filename.lower().endswith(".shp")]
            for shp in shps:
                gdf = gpd.read_file(f"/vsizip/{zpath}/{shp}")
                geom_types = sorted(gdf.geom_type.unique().tolist())
                fields = {
                    col: str(dt) for col, dt in gdf.dtypes.items() if col != gdf.geometry.name
                }
                results.append(
                    LayerMetadata(
                        name=Path(shp).stem,
                        kind="vector",
                        source_gdb=zpath.name,
                        geometry_type=", ".join(geom_types),
                        crs=gdf.crs.to_string() if gdf.crs else None,
                        extent=[float(x) for x in gdf.total_bounds],
                        row_count=int(len(gdf)),
                        fields=fields,
                        status="ok",
                    )
                )
        except Exception as exc:
            results.append(
                LayerMetadata(
                    name=zpath.name,
                    kind="vector",
                    source_gdb=zpath.name,
                    status="error",
                    error=f"Failed to read shapefile from zip: {exc}",
                )
            )
    return results


def inspect_all_gdb_layers(
    gdb_path: Path,
    compute_stats: bool = True,
) -> tuple[list[LayerMetadata], dict[str, str]]:
    """Inspect every vector, table, and raster layer in `gdb_path`.

    Returns `(layers, errors)` where `errors` maps failed driver calls to messages.
    """
    layers: list[LayerMetadata] = []
    errors: dict[str, str] = {}
    seen_names: set[str] = set()

    # 1. Vector & table layers via pyogrio
    try:
        vec_layers = pyogrio.list_layers(gdb_path)
        for name, geom_type in vec_layers:
            meta = inspect_vector_layer(gdb_path, str(name), geom_type, source_gdb=gdb_path.name)
            layers.append(meta)
            seen_names.add(str(name))
    except Exception as exc:
        errors[f"{gdb_path.name}::pyogrio.list_layers"] = (
            f"OGR vector listing failed ({exc}). "
            "Note: IOCG_Input_Data.gdb contains only rasters; IOCG_Prospectivity.gdb's "
            "TISA_Investigation_Area uses .cdf compression (read via IOCG_Prospectivity.zip)."
        )

    # 2. Raster layers via rasterio OpenFileGDB subdatasets
    subdatasets = list_gdb_raster_subdatasets(gdb_path)
    for sub in subdatasets:
        meta = inspect_raster_subdataset(sub, source_gdb=gdb_path.name, compute_stats=compute_stats)
        if meta.name not in seen_names:
            layers.append(meta)
            seen_names.add(meta.name)

    return layers, errors
