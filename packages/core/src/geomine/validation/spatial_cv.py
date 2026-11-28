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
