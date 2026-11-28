"""Spatial block cross-validation splitter (Phase 5).

Design decisions:
  - Unit of splitting is the spatial *block* (100 km), not the cell.
    This prevents spatial autocorrelation leakage between train and test.
  - Positives are spread across only 8 of 96 blocks.  Naive round-robin
    assignment leaves some folds with zero positives.  We use *stratified*
    block assignment: order blocks by ascending positive count, then
    distribute round-robin so each fold gets a balanced share.
  - ``n_folds=5`` is the default; must be <= number of positive blocks (8).
  - Fitted objects (scalers, imputers) are fitted on training folds only.
"""

from __future__ import annotations

from collections.abc import Iterator

import numpy as np
import pandas as pd


def _stratified_block_fold_assignment(
    blocks: pd.DataFrame,
    n_folds: int,
    seed: int = 42,
) -> pd.Series:
    """Assign blocks to folds so positives are distributed evenly.

    Parameters
    ----------
    blocks:
        DataFrame with columns ``block_id`` and ``n_positives``.
    n_folds:
        Number of folds.
    seed:
        Random seed for shuffling within strata.

    Returns
    -------
    pd.Series mapping block_id → fold index (0-based).
    """
    rng = np.random.default_rng(seed)
    df = blocks.copy().sort_values("n_positives", ascending=False)

    # Sort positive blocks first (descending), then shuffle zero-positive blocks
    pos_blocks = df[df["n_positives"] > 0]["block_id"].tolist()
    zero_blocks = df[df["n_positives"] == 0]["block_id"].tolist()
    rng.shuffle(zero_blocks)

    assignment: dict[str, int] = {}
    # Assign positive blocks round-robin (index 0,1,2,...,n_folds-1,0,1,...)
    for i, blk in enumerate(pos_blocks):
        assignment[blk] = i % n_folds
    # Assign zero blocks continuing the counter
    offset = len(pos_blocks)
    for i, blk in enumerate(zero_blocks):
        assignment[blk] = (offset + i) % n_folds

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

    Parameters
    ----------
    grid_df:
        Canonical grid with ``cell_id``, ``block_id``, ``in_study_area``.
    labels_df:
        Labels with ``cell_id`` and ``label`` (0/1).
    n_folds:
        Number of CV folds.  Default 5.
    seed:
        RNG seed for block shuffle.

    Yields
    ------
    (train_idx, test_idx) as 1-D integer arrays indexing into the
    *valid-cells-only* sub-DataFrame (i.e., grid_df[in_study_area]).
    """
    valid = grid_df[grid_df["in_study_area"]].copy()
    merged = valid.merge(labels_df[["cell_id", "label"]], on="cell_id", how="left")
    merged["label"] = merged["label"].fillna(0).astype(int)

    # Count positives per block
    block_pos = merged.groupby("block_id")["label"].sum().reset_index(name="n_positives")
    fold_map = _stratified_block_fold_assignment(block_pos, n_folds, seed)
    merged["fold"] = merged["block_id"].map(fold_map)

    all_idx = np.arange(len(merged))
    for f in range(n_folds):
        test_mask = merged["fold"] == f
        train_idx = all_idx[~test_mask]
        test_idx = all_idx[test_mask]
        yield train_idx, test_idx


def get_fold_assignments(
    grid_df: pd.DataFrame,
    labels_df: pd.DataFrame,
    n_folds: int = 5,
    seed: int = 42,
) -> pd.DataFrame:
    """Return a DataFrame mapping valid cell_id → fold index.

    Useful for reproducing fold assignments and for saving to parquet.
    """
    valid = grid_df[grid_df["in_study_area"]].copy()
    merged = valid.merge(labels_df[["cell_id", "label"]], on="cell_id", how="left")
    merged["label"] = merged["label"].fillna(0).astype(int)

    block_pos = merged.groupby("block_id")["label"].sum().reset_index(name="n_positives")
    fold_map = _stratified_block_fold_assignment(block_pos, n_folds, seed)
    merged["fold"] = merged["block_id"].map(fold_map)
    return merged[["cell_id", "block_id", "fold", "label"]]
