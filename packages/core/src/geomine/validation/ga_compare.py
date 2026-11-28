"""GA map comparison utilities (Phase 5).

Loads ga_baseline.parquet and scores_*.parquet to build a comparison table.
The GA maps (IOCG_Final, IOCG_C) are used ONLY as comparison targets —
never as features or labels.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from geomine.config import load_config
from geomine.validation.metrics import capture_at_k


def load_comparison_scores(art_dir: Path) -> pd.DataFrame:
    """Load all prospectivity scores (ours + GA) into one wide DataFrame.

    Returns a DataFrame indexed by cell_id with columns:
      score_all_families, score_no_high_risk, score_low_risk_only,
      baseline_score, ga_comprehensive, ga_consistent.
    """
    parts = []

    lr_path = art_dir / "scores_lr.parquet"
    if lr_path.exists():
        parts.append(pd.read_parquet(lr_path).set_index("cell_id"))

    baseline_path = art_dir / "scores_baseline.parquet"
    if baseline_path.exists():
        bl = pd.read_parquet(baseline_path)[["cell_id", "baseline_score"]]
        parts.append(bl.set_index("cell_id"))

    ga_path = art_dir / "ga_baseline.parquet"
    if ga_path.exists():
        ga = pd.read_parquet(ga_path)
        # Rename for clarity
        rename = {}
        if "IOCG_Final" in ga.columns:
            rename["IOCG_Final"] = "ga_comprehensive"
        if "IOCG_C" in ga.columns:
            rename["IOCG_C"] = "ga_consistent"
        ga = ga.rename(columns=rename)
        parts.append(ga.set_index("cell_id"))

    if not parts:
        raise FileNotFoundError(f"No score files found in {art_dir}")

    return pd.concat(parts, axis=1)


def top_k_overlap(
    scores_a: pd.Series,
    scores_b: pd.Series,
    k_pct: float = 10.0,
) -> float:
    """Fraction of top-K% cells shared between two score columns."""
    n = len(scores_a)
    n_top = max(1, int(n * k_pct / 100.0))
    top_a = set(scores_a.nlargest(n_top).index)
    top_b = set(scores_b.nlargest(n_top).index)
    return len(top_a & top_b) / n_top


def run_ga_compare(profile: str | None = None) -> pd.DataFrame:
    """Print a simple comparison table of all models on the full valid set."""
    cfg = load_config(profile=profile)
    assert cfg.paths.artifacts_dir is not None

    art_dir = cfg.paths.artifacts_dir
    labels_path = art_dir / "labels.parquet"
    grid_path = art_dir / "grid.parquet"

    if not labels_path.exists() or not grid_path.exists():
        raise FileNotFoundError("Run pipeline steps first.")

    labels_df = pd.read_parquet(labels_path)
    grid_df = pd.read_parquet(grid_path)

    valid_cell_ids = set(grid_df.loc[grid_df["in_study_area"], "cell_id"])
    pos_cells = set(labels_df.loc[labels_df["label"] == 1, "cell_id"])

    scores_df = load_comparison_scores(art_dir)
    scores_df = scores_df[scores_df.index.isin(valid_cell_ids)]

    y = scores_df.index.isin(pos_cells).astype(int)

    rows = []
    for col in scores_df.columns:
        sc = scores_df[col].fillna(0.0).to_numpy()
        rows.append(
            {
                "model": col,
                "capture_5": capture_at_k(y, sc, 5.0),
                "capture_10": capture_at_k(y, sc, 10.0),
                "capture_20": capture_at_k(y, sc, 20.0),
            }
        )

    result = pd.DataFrame(rows)
    print("[ga_compare] Full-data prospectivity comparison:")
    print(result.to_string(index=False))
    return result
