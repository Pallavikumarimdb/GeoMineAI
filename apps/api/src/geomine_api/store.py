"""In-memory artifact store loaded and validated at API startup."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml
from geomine.contracts import (
    BaselineScoresSchema,
    GridSchema,
    LabelsSchema,
    LRScoresSchema,
)
from geomine.features.registry import FAMILY_BY_NAME, FAMILY_LABELS, FAMILY_REGISTRY
from scipy.spatial import cKDTree

from geomine_api.geo import lonlat_to_metric

COMPONENTS = ("source", "energy", "pathway", "deposition")
EVIDENCE_BASES = ("geology_mapping", "geophysics", "crustal_model")


class ArtifactStore:
    """Validated numpy/cKDTree lookup store built from pipeline artifacts."""

    def __init__(self, artifacts_dir: Path, config_dir: Path, data_dir: Path) -> None:
        self.artifacts_dir = artifacts_dir
        self.config_dir = config_dir
        self.data_dir = data_dir
        self.started_at = time.monotonic()

        required = [
            "meta.json",
            "grid.parquet",
            "labels.parquet",
            "coverage.parquet",
            "scores_baseline.parquet",
            "scores_lr.parquet",
            "explain_baseline.parquet",
            "explain_logreg.parquet",
            "ga_baseline.parquet",
        ]
        missing = [f for f in required if not (artifacts_dir / f).exists()]
        if missing:
            raise RuntimeError(
                f"Artifacts not found in {artifacts_dir} (missing: {missing}). "
                "Run `make all` first."
            )

        self.meta: dict[str, Any] = json.loads(
            (artifacts_dir / "meta.json").read_text(encoding="utf-8")
        )

        # Validate contracts at startup
        grid_df = GridSchema.validate(pd.read_parquet(artifacts_dir / "grid.parquet"))
        labels_df = LabelsSchema.validate(pd.read_parquet(artifacts_dir / "labels.parquet"))
        BaselineScoresSchema.validate(pd.read_parquet(artifacts_dir / "scores_baseline.parquet"))
        LRScoresSchema.validate(pd.read_parquet(artifacts_dir / "scores_lr.parquet"))

        cov_df = pd.read_parquet(artifacts_dir / "coverage.parquet")
        exp_bl = pd.read_parquet(artifacts_dir / "explain_baseline.parquet")
        exp_lr = pd.read_parquet(artifacts_dir / "explain_logreg.parquet")
        ga_df = pd.read_parquet(artifacts_dir / "ga_baseline.parquet")

        # Valid cells only (aligned to grid order)
        valid_grid = grid_df[grid_df["in_study_area"]].reset_index(drop=True)
        self.n_valid = len(valid_grid)
        self.nrows = int(grid_df["row"].max() + 1)
        self.ncols = int(grid_df["col"].max() + 1)
        self.cell_size_m = float(self.meta["cell_size_m"])
        self.minx = float(grid_df["x_m"].min() - 0.5 * self.cell_size_m)
        self.maxy = float(grid_df["y_m"].max() + 0.5 * self.cell_size_m)

        # (nrows x ncols) int32 index with -1 for invalid cells
        self.index_grid = np.full((self.nrows, self.ncols), -1, dtype=np.int32)
        rows = valid_grid["row"].to_numpy(dtype=np.int64)
        cols = valid_grid["col"].to_numpy(dtype=np.int64)
        self.index_grid[rows, cols] = np.arange(self.n_valid, dtype=np.int32)

        self.cell_ids = valid_grid["cell_id"].to_numpy()
        self.x_m = valid_grid["x_m"].to_numpy(dtype=np.float32)
        self.y_m = valid_grid["y_m"].to_numpy(dtype=np.float32)
        self.lon = valid_grid["lon"].to_numpy(dtype=np.float32)
        self.lat = valid_grid["lat"].to_numpy(dtype=np.float32)
        self.area_km2 = valid_grid["area_m2"].to_numpy(dtype=np.float32) / 1e6

        # Align explanation & coverage tables to valid_grid order
        key = valid_grid[["cell_id"]]
        exp_bl = key.merge(exp_bl, on="cell_id", how="left")
        exp_lr = key.merge(exp_lr, on="cell_id", how="left")
        cov_v = key.merge(cov_df, on="cell_id", how="left")
        ga_v = key.merge(ga_df, on="cell_id", how="left")

        # Coverage & confidence
        self.has_geology = cov_v["has_geology"].fillna(False).to_numpy(dtype=bool)
        self.has_geophysics = cov_v["has_geophysics"].fillna(False).to_numpy(dtype=bool)
        self.has_crustal = cov_v["has_crustal"].fillna(False).to_numpy(dtype=bool)
        self.n_missing_families = cov_v["n_missing_families"].fillna(0).to_numpy(dtype=np.int32)
        self.confidence = exp_bl["confidence"].fillna("low").to_numpy()

        # Baseline arrays
        self.bl_score = exp_bl["score"].to_numpy(dtype=np.float32)
        self.bl_pct = exp_bl["percentile"].to_numpy(dtype=np.float32)
        self.bl_comps = np.column_stack(
            [exp_bl[f"comp_{c}"].to_numpy(dtype=np.float32) for c in COMPONENTS]
        )
        self.bl_comps_pct = np.column_stack(
            [self._pct_rank(self.bl_comps[:, i]) for i in range(len(COMPONENTS))]
        )
        self.bl_ln_contribs = np.column_stack(
            [exp_bl[f"ln_contrib_{c}"].to_numpy(dtype=np.float32) for c in COMPONENTS]
        )
        self.bl_floor_log_term = (
            float(exp_bl["floor_log_term"].iloc[0])
            if "floor_log_term" in exp_bl.columns
            else float(np.log(0.05))
        )
        self.bl_families = [s.family for s in FAMILY_REGISTRY if f"contrib_{s.family}" in exp_bl]
        self.bl_fam_values = (
            np.column_stack(
                [
                    exp_bl[f"fam_{f}"].fillna(0.0).to_numpy(dtype=np.float32)
                    for f in self.bl_families
                ]
            )
            if all(f"fam_{f}" in exp_bl.columns for f in self.bl_families)
            else np.ones((self.n_valid, len(self.bl_families)), dtype=np.float32)
        )
        self.bl_contribs = np.column_stack(
            [exp_bl[f"contrib_{f}"].to_numpy(dtype=np.float32) for f in self.bl_families]
        )
        self.bl_lifts = np.column_stack(
            [exp_bl[f"lift_{f}"].to_numpy(dtype=np.float32) for f in self.bl_families]
        )
        bl_masked_lifts = np.where(self.bl_fam_values > 0.0, self.bl_lifts, -np.inf)
        self.bl_top_driver_fam = self._top_driver_family(self.bl_families, bl_masked_lifts)

        # Logreg arrays
        self.lr_score = exp_lr["score"].to_numpy(dtype=np.float32)
        self.lr_pct = exp_lr["percentile"].to_numpy(dtype=np.float32)
        self.lr_logit = exp_lr["logit"].to_numpy(dtype=np.float32)
        self.lr_intercept = float(exp_lr["intercept"].iloc[0])
        self.lr_comps = np.column_stack(
            [exp_lr[f"comp_{c}"].to_numpy(dtype=np.float32) for c in COMPONENTS]
        )
        self.lr_comps_pct = np.column_stack(
            [self._pct_rank(self.lr_comps[:, i]) for i in range(len(COMPONENTS))]
        )
        self.lr_families = [s.family for s in FAMILY_REGISTRY if f"contrib_{s.family}" in exp_lr]
        self.lr_contribs = np.column_stack(
            [exp_lr[f"contrib_{f}"].to_numpy(dtype=np.float32) for f in self.lr_families]
        )
        self.lr_lifts = np.column_stack(
            [exp_lr[f"lift_{f}"].to_numpy(dtype=np.float32) for f in self.lr_families]
        )
        self.lr_top_driver_fam = self._top_driver_family(self.lr_families, self.lr_lifts)

        # Post-hoc GA comparison arrays (never used in model scoring)
        self.ga_comp_score, self.ga_comp_pct, self.ga_comp_comps_pct = self._load_ga_arrays(
            ga_v, "IOCG_Final", "IOCG_Final"
        )
        self.ga_cons_score, self.ga_cons_pct, self.ga_cons_comps_pct = self._load_ga_arrays(
            ga_v, "IOCG_C", "IOCG_C"
        )

        # Known deposits & cKDTree
        self.deposits = self._load_deposits(labels_df)
        if self.deposits:
            dep_xy = np.array([[d["x_m"], d["y_m"]] for d in self.deposits], dtype=np.float64)
            self.deposit_tree: cKDTree | None = cKDTree(dep_xy)
            dep_dists, _ = self.deposit_tree.query(np.column_stack([self.x_m, self.y_m]), k=1)
            self.cell_dist_to_deposit_km = (dep_dists / 1000.0).astype(np.float32)
        else:
            self.deposit_tree = None
            self.cell_dist_to_deposit_km = np.full(self.n_valid, 1e6, dtype=np.float32)

        # Static JSON / YAML metadata
        layers_json = artifacts_dir / "layers" / "layers.json"
        self.layers: list[dict[str, Any]] = (
            json.loads(layers_json.read_text(encoding="utf-8")) if layers_json.exists() else []
        )
        fp_path = artifacts_dir / "layers" / "footprint.geojson"
        self.footprint_geojson: dict[str, Any] = (
            json.loads(fp_path.read_text(encoding="utf-8"))
            if fp_path.exists()
            else {"type": "FeatureCollection", "features": []}
        )
        places_path = config_dir / "places.yaml"
        self.places: list[dict[str, Any]] = (
            (yaml.safe_load(places_path.read_text(encoding="utf-8")) or {}).get("places", [])
            if places_path.exists()
            else []
        )
        layers_cfg_path = config_dir / "layers.yaml"
        self.driver_templates: dict[str, str] = (
            (yaml.safe_load(layers_cfg_path.read_text(encoding="utf-8")) or {}).get(
                "driver_templates", {}
            )
            if layers_cfg_path.exists()
            else {}
        )

    @staticmethod
    def _top_driver_family(families: list[str], lifts: np.ndarray) -> np.ndarray:
        best = np.argmax(lifts, axis=1)
        return np.array([families[i] for i in best])

    @staticmethod
    def _pct_rank(arr: np.ndarray) -> np.ndarray:
        return (pd.Series(arr).rank(method="average", pct=True).to_numpy() * 100.0).astype(
            np.float32
        )

    def _load_ga_arrays(
        self, ga_v: pd.DataFrame, score_col: str, prefix: str
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        sc = (
            ga_v[score_col].fillna(0.0).to_numpy(dtype=np.float32)
            if score_col in ga_v.columns
            else np.zeros(self.n_valid, dtype=np.float32)
        )
        pct = self._pct_rank(sc)
        comp_suffix = {
            "source": "S_norm",
            "energy": "D_norm",
            "pathway": "P_norm",
            "deposition": "T_norm",
        }
        comp_pcts = []
        for c in COMPONENTS:
            col = f"{prefix}_{comp_suffix[c]}"
            vals = (
                ga_v[col].fillna(0.0).to_numpy(dtype=np.float32)
                if col in ga_v.columns
                else np.zeros(self.n_valid, dtype=np.float32)
            )
            comp_pcts.append(self._pct_rank(vals))
        return sc, pct, np.column_stack(comp_pcts)

    def _load_deposits(self, labels_df: pd.DataFrame) -> list[dict[str, Any]]:
        """Load the 28 IOCG deposits from deposits.parquet (or labels fallback)."""
        dep_path = self.artifacts_dir / "deposits.parquet"
        cell_lookup = {str(cid): idx for idx, cid in enumerate(self.cell_ids)}

        if dep_path.exists():
            sub = pd.read_parquet(dep_path)
            out: list[dict[str, Any]] = []
            for _, r in sub.iterrows():
                lon, lat = float(r["Longitude"]), float(r["Latitude"])
                xm, ym = lonlat_to_metric(lon, lat)
                idx = self.lookup_cell_xy(xm, ym)
                if idx < 0:
                    continue
                out.append(
                    {
                        "name": str(r["Deposit"]),
                        "type": str(r["Principal deposit type"]),
                        "district": str(r["District"]),
                        "lon": lon,
                        "lat": lat,
                        "x_m": xm,
                        "y_m": ym,
                        "cell_idx": idx,
                        "cell_id": str(self.cell_ids[idx]),
                    }
                )
            return out

        # Synthetic / CI fallback: derive deposit points from positive cells in labels.parquet
        pos_ids = set(labels_df.loc[labels_df["label"] == 1, "cell_id"])
        out = []
        for cid in sorted(pos_ids):
            idx = cell_lookup.get(str(cid), -1)
            if idx < 0:
                continue
            lon, lat = float(self.lon[idx]), float(self.lat[idx])
            out.append(
                {
                    "name": f"Deposit_{cid}",
                    "type": "IOCG (synthetic)",
                    "district": "Tennant Creek" if lon < 137.0 else "Cloncurry-Mount Isa",
                    "lon": lon,
                    "lat": lat,
                    "x_m": float(self.x_m[idx]),
                    "y_m": float(self.y_m[idx]),
                    "cell_idx": idx,
                    "cell_id": str(cid),
                }
            )
        return out

    def lookup_cell_xy(self, x_m: float, y_m: float) -> int:
        """O(1) grid index lookup for (x_m, y_m) in EPSG:3577. Returns -1 if invalid."""
        col = int(np.floor((x_m - self.minx) / self.cell_size_m))
        row = int(np.floor((self.maxy - y_m) / self.cell_size_m))
        if 0 <= row < self.nrows and 0 <= col < self.ncols:
            return int(self.index_grid[row, col])
        return -1

    @staticmethod
    def family_label(fam: str) -> str:
        return FAMILY_LABELS.get(fam, fam)

    @staticmethod
    def family_component(fam: str) -> str:
        return FAMILY_BY_NAME[fam].component

    def driver_template(self, fam: str) -> str:
        return self.driver_templates.get(
            fam, f"{self.family_label(fam)} ({self.family_component(fam)})"
        )
