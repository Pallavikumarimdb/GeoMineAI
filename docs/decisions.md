# GeoMine Architectural & Geospatial Decisions

This document explains key geospatial and modelling choices in plain language.

## 1. Why GDA94 / Australian Albers (EPSG:3577)?
Source data from Geoscience Australia is in **GDA94 geographic coordinates (EPSG:4283)**, where units are degrees of longitude and latitude. A degree of longitude shrinks as you move away from the equator, so measuring distances or cell areas in degrees introduces distortion.
**EPSG:3577 (GDA94 / Australian Albers)** is a metric equal-area projection designed for Australia:
- Every grid cell has the exact same area in square metres ($m^2$).
- Euclidean distances (e.g. distance to faults, spatial CV block sizes $\ge 50\text{ km}$) are measured directly in metres.

## 2. GDAL / Rasterio Support for Esri File Geodatabase (`.gdb`) Rasters
Verified during Phase 0 setup on Windows:
- `rasterio==1.5.2` ships with **GDAL 3.12.2** (>= 3.7 required for `OpenFileGDB` raster support).
- `pyogrio==0.13.0` ships with **GDAL 3.12.4**.
No conda-forge/pixi or Docker workaround was needed; standard `uv sync --all-packages` wheels include GDAL 3.12.
In Phase 1, `rasterio` opened all 32 rasters in `IOCG_Input_Data.gdb` and all 10 rasters in `IOCG_Prospectivity.gdb` cleanly. `pyogrio.list_layers` reported `Permission denied` / ArcGIS `.cdf` compressed data format warning on `TISA_Investigation_Area` in `IOCG_Prospectivity.gdb`; this vector mask is not required because our study area bounding box is defined in `config/grid.yaml`.
