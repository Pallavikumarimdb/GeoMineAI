"""Validation plots (Gate 3: success-rate curves with bootstrap 95% CI bands)."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", tempfile.gettempdir())

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from geomine.validation.metrics import success_rate_curve_with_ci

MODEL_STYLES: dict[str, tuple[str, str, str]] = {
    "no_high_risk": ("LR no_high_risk (14 fam)", "#1f77b4", "-"),
    "all_families": ("LR all_families (18 fam)", "#ff7f0e", "-"),
    "low_risk_only": ("LR low_risk_only (5 fam)", "#9467bd", "-."),
    "baseline": ("Baseline (geom. mean)", "#2ca02c", "-"),
    "ga_comprehensive": ("GA Comprehensive (IOCG_Final)", "#d62728", "--"),
    "ga_consistent": ("GA Consistent (IOCG_C)", "#8c564b", ":"),
}


def plot_success_rate_curves(
    pooled_scores: dict[str, tuple[np.ndarray, np.ndarray]],
    out_paths: list[Path],
    title: str = "Pooled Spatial Block CV Success-Rate Curves (95% Deposit Bootstrap CI)",
) -> None:
    """Plot 0-100% area vs deposit capture rate for all models + random diagonal."""
    fig, ax = plt.subplots(figsize=(8.5, 6.0), dpi=150)

    # Random baseline diagonal
    ax.plot(
        [0, 100], [0, 100], color="#7f7f7f", linestyle=":", linewidth=1.2, label="Random (y = x)"
    )

    percentiles = np.linspace(0.0, 100.0, 101)
    for model_name, (y_pooled, ranks_pooled) in pooled_scores.items():
        curve = success_rate_curve_with_ci(y_pooled, ranks_pooled, percentiles=percentiles)
        label, color, ls = MODEL_STYLES.get(model_name, (model_name, "#333333", "-"))
        ax.plot(
            curve["pct_area"],
            curve["capture_rate"] * 100.0,
            label=label,
            color=color,
            linestyle=ls,
            linewidth=2.0,
        )
        ax.fill_between(
            curve["pct_area"],
            curve["ci_low"] * 100.0,
            curve["ci_high"] * 100.0,
            color=color,
            alpha=0.10,
        )

    ax.set_xlim(0, 100)
    ax.set_ylim(0, 102)
    ax.set_xlabel("Prospective Area Selected (%)", fontsize=11)
    ax.set_ylabel("Held-Out Deposits Captured (%)", fontsize=11)
    ax.set_title(title, fontsize=12)
    ax.grid(True, alpha=0.3)
    ax.legend(loc="lower right", fontsize=8.5, framealpha=0.92)
    fig.tight_layout()

    for p in out_paths:
        p.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(p, dpi=150)
    plt.close(fig)
