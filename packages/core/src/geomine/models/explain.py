"""Model explanation and run-metadata utilities (Phase 6).

Provides:
  - ``compute_lr_coefficients``: standardized logistic-regression weights and
    odds ratios per family for each ablation.
  - ``write_meta_json``: writes ``<artifacts_dir>/meta.json`` for the future
    FastAPI server (``apps/api``) and UI.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from geomine.config import GeoMineConfig, load_config
from geomine.features.registry import FAMILY_BY_NAME, FAMILY_REGISTRY
from geomine.models.logreg import ABLATIONS, _ablation_columns, _make_pipeline


def compute_lr_coefficients(
    features_df: pd.DataFrame,
    labels_df: pd.DataFrame,
    grid_df: pd.DataFrame,
) -> pd.DataFrame:
    """Fit full-data LR pipelines and return standardized coefficients per family."""
    valid_mask = grid_df["in_study_area"].to_numpy()
    valid_features = features_df[valid_mask].reset_index(drop=True)
    valid_labels = valid_features[["cell_id"]].merge(
        labels_df[["cell_id", "label"]], on="cell_id", how="left"
    )
    y = valid_labels["label"].fillna(0).astype(int).to_numpy()
    available_fams = [s.family for s in FAMILY_REGISTRY if s.family in features_df.columns]

    rows: list[dict[str, Any]] = []
    for ablation in ABLATIONS:
        cols = _ablation_columns(ablation, available_fams)
        X = valid_features[cols].to_numpy(dtype=np.float64)
        pipe = _make_pipeline()
        pipe.fit(X, y)
        lr = pipe.named_steps["lr"]
        coefs = lr.coef_[0]
        intercept = float(lr.intercept_[0])
        for fam, coef in zip(cols, coefs, strict=False):
            spec = FAMILY_BY_NAME[fam]
            rows.append(
                {
                    "ablation": ablation,
                    "family": fam,
                    "component": spec.component,
                    "leakage_risk": spec.leakage_risk,
                    "coef": float(coef),
                    "odds_ratio": float(np.exp(coef)),
                    "intercept": intercept,
                }
            )
    return pd.DataFrame(rows)


def write_meta_json(
    cfg: GeoMineConfig,
    art_dir: Path,
) -> Path:
    """Write `<artifacts_dir>/meta.json` summarizing grid, counts, and CV metrics."""
    grid_df = pd.read_parquet(art_dir / "grid.parquet")
    labels_df = pd.read_parquet(art_dir / "labels.parquet")

    valid_df = grid_df[grid_df["in_study_area"]]
    n_pos = int(
        valid_df[["cell_id"]]
        .merge(labels_df[["cell_id", "label"]], on="cell_id", how="left")["label"]
        .fillna(0)
        .sum()
    )

    cv_summary: list[dict[str, Any]] = []
    cv_path = art_dir / "cv_summary.parquet"
    if cv_path.exists():
        cv_summary = pd.read_parquet(cv_path).to_dict(orient="records")

    artifacts = sorted(p.name for p in art_dir.iterdir() if p.is_file() and p.name != "meta.json")

    meta = {
        "profile": cfg.grid.active_profile,
        "cell_size_m": cfg.grid.cell_size_m,
        "block_size_m": cfg.grid.block_size_m,
        "crs_metric": cfg.grid.crs_metric,
        "crs_source": cfg.grid.crs_source,
        "config_hash": cfg.config_hash(),
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "counts": {
            "total_cells": int(len(grid_df)),
            "valid_cells": int(len(valid_df)),
            "spatial_blocks": int(valid_df["block_id"].nunique()),
            "positive_cells": n_pos,
        },
        "cv_summary": cv_summary,
        "artifacts": artifacts,
        "attribution": "Contains data from Geoscience Australia, licensed under CC BY 4.0.",
    }

    out_path = art_dir / "meta.json"
    out_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return out_path


def run_explain(profile: str | None = None) -> tuple[Path, Path]:
    """Generate `lr_coefficients.parquet` and `meta.json` in `<artifacts_dir>`."""
    cfg = load_config(profile=profile)
    assert cfg.paths.artifacts_dir is not None
    art_dir = cfg.paths.artifacts_dir

    features_df = pd.read_parquet(art_dir / "features.parquet")
    labels_df = pd.read_parquet(art_dir / "labels.parquet")
    grid_df = pd.read_parquet(art_dir / "grid.parquet")

    coef_df = compute_lr_coefficients(features_df, labels_df, grid_df)
    coef_path = art_dir / "lr_coefficients.parquet"
    coef_df.to_parquet(coef_path, index=False)

    meta_path = write_meta_json(cfg, art_dir)
    print(f"[explain] Wrote {coef_path} and {meta_path}")
    return coef_path, meta_path
