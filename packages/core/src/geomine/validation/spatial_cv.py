"""Spatial block cross-validation splitter (Phase 5 + Gate 3 repeats).

Design decisions:
  - Unit of splitting is the spatial *block* (100 km), not the cell.
    This prevents spatial autocorrelation leakage between train and test.
  - Positives are spread across only 8 of 96 blocks.  We use *stratified*
    block assignment: blocks are grouped by positive count, shuffled within
    equal-count strata using ``seed``, and assigned round-robin so every fold
    receives a balanced share of positives.
  - Note on label usage: stratifying blocks by positive count uses deposit
    labels for fold assignment (to prevent zero-positive folds) but NEVER for
    features, scaling, imputation, or model fitting.
  - ``random_cv_splits`` is provided strictly as an invalid contrast baseline
    ("NOT a valid headline metric") to demonstrate spatial autocorrelation leakage.
"""

from __future__ import annotations

from collections.abc import Iterator

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from sklearn.model_selection import StratifiedKFold


def _stratified_block_fold_assignment(
    blocks: pd.DataFrame,
    n_folds: int,
    seed: int = 42,
) -> pd.Series:
    """Assign blocks to folds so positives are distributed evenly across repeats.

    Shuffles blocks within equal-positive-count strata so different seeds
    produce different block-to-fold pairings while keeping positive counts
    balanced across folds.
    """
    rng = np.random.default_rng(seed)

    # Shuffle within each positive-count stratum (descending by n_positives)
    ordered_blocks: list[str] = []
    for n_pos_val in sorted(blocks["n_positives"].unique(), reverse=True):
        blk_list = blocks.loc[blocks["n_positives"] == n_pos_val, "block_id"].tolist()
        rng.shuffle(blk_list)
        ordered_blocks.extend(blk_list)

    assignment: dict[str, int] = {}
    for i, blk in enumerate(ordered_blocks):
        assignment[blk] = i % n_folds

    return pd.Series(assignment, name="fold")


def spatial_block_cv_splits(
    grid_df: pd.DataFrame,
    labels_df: pd.DataFrame,
    n_folds: int = 5,
    seed: int = 42,
) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """Yield (train_idx, test_idx) index pairs for spatial block CV.

    Only returns indices for valid study-area cells (``in_study_area=True``).
    Each fold holds out all cells from a disjoint set of spatial blocks.
    """
    valid = grid_df[grid_df["in_study_area"]].copy()
    merged = valid.merge(labels_df[["cell_id", "label"]], on="cell_id", how="left")
    merged["label"] = merged["label"].fillna(0).astype(int)

    block_pos = merged.groupby("block_id")["label"].sum().reset_index(name="n_positives")
    fold_map = _stratified_block_fold_assignment(block_pos, n_folds, seed)
    merged["fold"] = merged["block_id"].map(fold_map)

    all_idx = np.arange(len(merged))
    for f in range(n_folds):
        test_mask = merged["fold"] == f
        yield all_idx[~test_mask], all_idx[test_mask]


def get_fold_assignments(
    grid_df: pd.DataFrame,
    labels_df: pd.DataFrame,
    n_folds: int = 5,
    seed: int = 42,
) -> pd.DataFrame:
    """Return a DataFrame mapping valid cell_id -> fold index."""
    valid = grid_df[grid_df["in_study_area"]].copy()
    merged = valid.merge(labels_df[["cell_id", "label"]], on="cell_id", how="left")
    merged["label"] = merged["label"].fillna(0).astype(int)

    block_pos = merged.groupby("block_id")["label"].sum().reset_index(name="n_positives")
    fold_map = _stratified_block_fold_assignment(block_pos, n_folds, seed)
    merged["fold"] = merged["block_id"].map(fold_map)
    return merged[["cell_id", "block_id", "fold", "label"]]


def random_cv_splits(
    y: np.ndarray,
    n_folds: int = 5,
    seed: int = 42,
) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """Yield random cell-level stratified CV splits.

    WARNING: NOT a valid headline metric. Provided solely as a contrast to
    illustrate spatial autocorrelation leakage when cells are split randomly.
    """
    skf = StratifiedKFold(n_splits=n_folds, shuffle=True, random_state=seed)
    yield from skf.split(np.zeros(len(y)), y)


def buffered_spatial_block_cv_splits(
    grid_df: pd.DataFrame,
    labels_df: pd.DataFrame,
    buffer_m: float = 50000.0,
    n_folds: int = 5,
    seed: int = 42,
) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """Yield (train_idx, test_idx) removing training cells within ``buffer_m`` of test cells."""
    valid = grid_df[grid_df["in_study_area"]].reset_index(drop=True)
    coords = valid[["x_m", "y_m"]].to_numpy(dtype=np.float64)

    for train_idx, test_idx in spatial_block_cv_splits(
        grid_df, labels_df, n_folds=n_folds, seed=seed
    ):
        test_tree = cKDTree(coords[test_idx])
        dists, _ = test_tree.query(coords[train_idx], k=1)
        keep_mask = dists > buffer_m
        yield train_idx[keep_mask], test_idx


def cross_block_deposit_pairs(
    grid_df: pd.DataFrame,
    labels_df: pd.DataFrame,
    fold_df: pd.DataFrame,
    max_dist_m: float = 20000.0,
) -> list[dict[str, object]]:
    """Return positive cell pairs <= ``max_dist_m`` apart that lie in different blocks."""
    valid = grid_df[grid_df["in_study_area"]].merge(
        labels_df[["cell_id", "label"]], on="cell_id", how="left"
    )
    valid = valid.merge(fold_df[["cell_id", "fold"]], on="cell_id", how="left")
    pos = valid[valid["label"] == 1].reset_index(drop=True)
    coords = pos[["x_m", "y_m"]].to_numpy(dtype=np.float64)
    pairs: list[dict[str, object]] = []
    for i in range(len(pos)):
        for j in range(i + 1, len(pos)):
            dist = float(np.hypot(coords[i, 0] - coords[j, 0], coords[i, 1] - coords[j, 1]))
            if dist <= max_dist_m and pos.loc[i, "block_id"] != pos.loc[j, "block_id"]:
                pairs.append(
                    {
                        "cell_a": str(pos.loc[i, "cell_id"]),
                        "cell_b": str(pos.loc[j, "cell_id"]),
                        "block_a": str(pos.loc[i, "block_id"]),
                        "block_b": str(pos.loc[j, "block_id"]),
                        "fold_a": int(pos.loc[i, "fold"]),
                        "fold_b": int(pos.loc[j, "fold"]),
                        "same_fold": bool(pos.loc[i, "fold"] == pos.loc[j, "fold"]),
                        "dist_km": dist / 1000.0,
                    }
                )
    return pairs


def lodo_splits(
    grid_df: pd.DataFrame,
    lon_split: float = 137.0,
) -> list[tuple[str, np.ndarray, np.ndarray]]:
    """Return Leave-One-District-Out (train_idx, test_idx) splits by ``lon < lon_split``."""
    valid = grid_df[grid_df["in_study_area"]].reset_index(drop=True)
    tc_mask = (valid["lon"] < lon_split).to_numpy()
    mi_mask = ~tc_mask
    idx = np.arange(len(valid))
    return [
        ("Train TC -> Test Cloncurry-MtIsa", idx[tc_mask], idx[mi_mask]),
        ("Train Cloncurry-MtIsa -> Test TC", idx[mi_mask], idx[tc_mask]),
    ]
