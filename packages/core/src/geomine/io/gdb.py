"""Esri File Geodatabase (.gdb) and companion ZIP vector layer readers."""

from __future__ import annotations

import zipfile
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pyogrio
import rasterio
from rasterio.windows import Window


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
    n_unique_capped: str | None = None  # e.g. "2" or ">50"
    top5_values: list[list[Any]] | None = None  # [[value, pct], ...]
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


def _compute_raster_stats_windowed(
    src: rasterio.DatasetReader,
    strip_rows: int = 1024,
    unique_cap: int = 50,
) -> dict[str, Any]:
    """Compute raster stats strip-by-strip to keep peak memory low (~40 MB)."""
    nd = src.nodata
    total = src.height * src.width
    nd_count = 0
    zero_count = 0
    valid_count = 0
    vmin: float | None = None
    vmax: float | None = None
    val_counts: Counter[float] = Counter()
    capped = False

    for row_off in range(0, src.height, strip_rows):
        h = min(strip_rows, src.height - row_off)
        arr = src.read(1, window=Window(0, row_off, src.width, h))
        if nd is not None and not (isinstance(nd, float) and np.isnan(nd)):
            nd_mask = arr == nd
        elif np.issubdtype(arr.dtype, np.floating):
            nd_mask = np.isnan(arr)
        else:
            nd_mask = np.zeros(arr.shape, dtype=bool)

        nd_count += int(nd_mask.sum())
        valid = arr[~nd_mask]
        if valid.size == 0:
            continue

        valid_count += int(valid.size)
        zero_count += int((valid == 0).sum())
        smin = float(valid.min())
        smax = float(valid.max())
        vmin = smin if vmin is None else min(vmin, smin)
        vmax = smax if vmax is None else max(vmax, smax)

        if not capped:
            uniq, cnts = np.unique(valid, return_counts=True)
            if len(uniq) > unique_cap or len(val_counts) + len(uniq) > 500:
                capped = True
                # Keep top 10 from this strip for approximate top-5
                order = np.argsort(-cnts)[:10]
                for idx in order:
                    val_counts[round(float(uniq[idx]), 6)] += int(cnts[idx])
            else:
                for u, c in zip(uniq, cnts, strict=False):
                    val_counts[round(float(u), 6)] += int(c)

    pct_nd = round(100.0 * nd_count / total, 2) if total else 0.0
    pct_zero = round(100.0 * zero_count / valid_count, 2) if valid_count else 0.0
    n_unique_capped = (
        f">{unique_cap}" if (capped or len(val_counts) > unique_cap) else str(len(val_counts))
    )
    top5 = (
        [[val, round(100.0 * cnt / valid_count, 2)] for val, cnt in val_counts.most_common(5)]
        if valid_count
        else []
    )

    return {
        "value_range": [vmin, vmax] if vmin is not None and vmax is not None else None,
        "pct_nodata": pct_nd,
        "pct_zero": pct_zero,
        "n_unique_capped": n_unique_capped,
        "top5_values": top5,
    }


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
            stats = _compute_raster_stats_windowed(src) if compute_stats else {}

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
                value_range=stats.get("value_range"),
                pct_nodata=stats.get("pct_nodata"),
                pct_zero=stats.get("pct_zero"),
                n_unique_capped=stats.get("n_unique_capped"),
                top5_values=stats.get("top5_values"),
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

    Returns `(layers, errors)` where `errors` maps expected/failed driver notes.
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
        err_msg = str(exc).replace(str(gdb_path), gdb_path.name)
        errors[f"{gdb_path.name}::OGR_vector_listing"] = (
            f"Expected OGR vector listing error ({err_msg}). "
            "IOCG_Input_Data.gdb is raster-only (32 ESRI rasters, confirmed by "
            "Metadata Statement180920.docx and IOCG_Input_Data.zip); IOCG_Prospectivity.gdb's "
            "only vector layer (TISA_Investigation_Area) uses .cdf compression and is read "
            "from IOCG_Prospectivity.zip."
        )

    # 2. Raster layers via rasterio OpenFileGDB subdatasets
    subdatasets = list_gdb_raster_subdatasets(gdb_path)
    for sub in subdatasets:
        meta = inspect_raster_subdataset(sub, source_gdb=gdb_path.name, compute_stats=compute_stats)
        if meta.name not in seen_names:
            layers.append(meta)
            seen_names.add(meta.name)

    return layers, errors
