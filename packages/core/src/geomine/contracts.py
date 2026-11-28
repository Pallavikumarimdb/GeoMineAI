"""Data contracts (Pandera / Pydantic schemas) for all artifacts.

The future FastAPI server (`apps/api`) will read artifacts exclusively through
these schemas.
"""

from __future__ import annotations

import pandera.pandas as pa
from pandera.typing import Series


class GridSchema(pa.DataFrameModel):
    """Schema for `artifacts/grid.parquet`."""

    cell_id: Series[str] = pa.Field(unique=True)
    row: Series[int] = pa.Field(ge=0)
    col: Series[int] = pa.Field(ge=0)
    x_m: Series[float]
    y_m: Series[float]
    lon: Series[float] = pa.Field(ge=-180.0, le=180.0)
    lat: Series[float] = pa.Field(ge=-90.0, le=90.0)
    area_m2: Series[float] = pa.Field(gt=0.0)
    block_id: Series[str]
    footprint_coverage: Series[float] = pa.Field(ge=0.0, le=1.0)
    in_study_area: Series[bool]


class LabelsSchema(pa.DataFrameModel):
    """Schema for `artifacts/labels.parquet`."""

    cell_id: Series[str] = pa.Field(unique=True)
    label: Series[int] = pa.Field(isin=[0, 1])
    n_deposits: Series[int] = pa.Field(ge=0)
