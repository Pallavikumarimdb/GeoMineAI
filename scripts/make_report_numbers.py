"""Generate docs/report_numbers.md directly from GeoMine artifacts and eval results."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from geomine_api.services.prospectivity import get_targets
from geomine_api.store import ArtifactStore


def main() -> None:
    art = Path("artifacts")
    meta = json.loads((art / "meta.json").read_text(encoding="utf-8"))
    deps = pd.read_parquet(art / "deposits.parquet")
    pooled = pd.read_parquet(art / "cv_pooled.parquet")
    pooled_r0 = pooled[pooled["repeat"] == 0].copy()
    buf = pd.read_parquet(art / "cv_buffered.parquet")
    lodo = pd.read_parquet(art / "cv_lodo.parquet")
    abl = pd.read_parquet(art / "cv_baseline_ablations.parquet")
    scores_bl = pd.read_parquet(art / "scores_baseline.parquet")
    scores_lr = pd.read_parquet(art / "scores_lr.parquet")

    store = ArtifactStore(artifacts_dir=art, config_dir=Path("config"), data_dir=Path("data"))
    targets_res = get_targets(
        store,
        n=10,
        min_km_from_known=10.0,
        min_spacing_km=20.0,
        bbox=None,
        model="baseline",
        min_confidence="any",
    )

    # Low-scoring deposits (<50th percentile in baseline)
    merged = deps.merge(scores_bl[["cell_id", "baseline_score"]], on="cell_id", how="left").merge(
        scores_lr[["cell_id", "score_no_high_risk"]], on="cell_id", how="left"
    )
    valid_bl = scores_bl["baseline_score"].dropna()
    merged["bl_pct"] = merged["baseline_score"].apply(
        lambda s: round(float((valid_bl <= s).mean() * 100.0), 1) if pd.notna(s) else None
    )
    low_deps = merged[merged["bl_pct"] < 50.0].sort_values("bl_pct")

    lines: list[str] = [
        "# GeoMine Report Numbers (Generated)",
        "",
        "## 1. Grid, Inventory & Labels",
        f"- `counts`: `{meta['counts']}`",
        f"- `config_hash`: `{meta['config_hash']}`",
        f"- Deposit types: `{deps['Principal deposit type'].value_counts().to_dict()}`",
        f"- Districts: `{deps['District'].value_counts().to_dict()}`",
        f"- Unique positive blocks: `{deps['block_id'].nunique()}`",
        "",
        "## 2. Pooled Spatial CV (Repeat 0, n=25, 8 blocks)",
        "| Model | AUC [Block 95% CI] | Cap@5% | Cap@10% [Block 95% CI] | Cap@20% |",
        "|---|---:|---:|---:|---:|",
    ]
    for _, r in pooled_r0.iterrows():
        lines.append(
            f"| `{r['model']}` | {r['auc']:.3f} [{r['block_auc_ci_low']:.3f}, "
            f"{r['block_auc_ci_high']:.3f}] | {r['capture_5'] * 100:.1f}% | "
            f"{r['capture_10'] * 100:.1f}% [{r['block_capture_10_ci_low'] * 100:.1f}%, "
            f"{r['block_capture_10_ci_high'] * 100:.1f}%] | {r['capture_20'] * 100:.1f}% |"
        )

    lines.extend(
        [
            "",
            "## 3. 50 km Buffered Spatial CV (n=20, 6 blocks)",
            "| Model | AUC [Block 95% CI] | Cap@10% |",
            "|---|---:|---:|",
        ]
    )
    for _, r in buf.iterrows():
        lines.append(
            f"| `{r['model']}` | {r['auc']:.3f} [{r['block_auc_ci_low']:.3f}, "
            f"{r['block_auc_ci_high']:.3f}] | {r['capture_10'] * 100:.1f}% |"
        )

    lines.extend(
        [
            "",
            "## 4. Leave-One-District-Out (indicative: 4 blocks per district)",
            "| Transfer | Model | n | AUC [Block 95% CI] | Cap@10% |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for _, r in lodo.iterrows():
        lines.append(
            f"| {r['transfer']} | `{r['model']}` | {int(r['n_deposits'])} | "
            f"{r['auc']:.3f} [{r['block_auc_ci_low']:.3f}, {r['block_auc_ci_high']:.3f}] | "
            f"{r['capture_10'] * 100:.1f}% |"
        )

    lines.extend(
        [
            "",
            "## 5. Baseline Ablations (Pooled n=25)",
            "| Ablation | AUC [Block 95% CI] | Cap@10% |",
            "|---|---:|---:|",
        ]
    )
    for _, r in abl.iterrows():
        lines.append(
            f"| `{r['model']}` | {r['auc']:.3f} [{r['block_auc_ci_low']:.3f}, "
            f"{r['block_auc_ci_high']:.3f}] | {r['capture_10'] * 100:.1f}% |"
        )

    lines.extend(
        [
            "",
            "## 6. Top 10 Exploration Targets (min_km_from_known=10, min_spacing_km=20)",
            "| Rank | Cell | District | Lat | Lon | Score | Pct | Nearest Known Deposit | Reason |",
            "|---:|---|---|---:|---:|---:|---:|---|---|",
        ]
    )
    for t in targets_res.targets:
        nd = (
            f"{t.nearest_known_deposit.name} ({t.nearest_known_deposit.distance_km} km)"
            if t.nearest_known_deposit
            else "N/A"
        )
        lines.append(
            f"| {t.rank} | `{t.cell_id}` | {t.district} | {t.lat:.4f} | {t.lon:.4f} | "
            f"{t.score:.1f} | {t.percentile:.1f} | {nd} | {t.reason} |"
        )

    lines.extend(
        [
            "",
            "## 7. Low-Scoring Deposits (<50th percentile in baseline)",
            "| Deposit | Type | District | Baseline Score | Baseline Pct |",
            "|---|---|---|---:|---:|",
        ]
    )
    for _, r in low_deps.iterrows():
        lines.append(
            f"| {r['Deposit']} | {r['Principal deposit type']} | {r['District']} | "
            f"{r['baseline_score']:.2f} | {r['bl_pct']:.1f} |"
        )

    live_dir = Path("eval/results/live")
    latest_live = Path("eval/results/latest.md")
    lines.extend(["", "## 8. Live Analyst Evaluation (`eval/results/live/`)", ""])
    if live_dir.is_dir() and any(live_dir.iterdir()) and latest_live.exists():
        lines.append(latest_live.read_text(encoding="utf-8").strip())
    else:
        lines.append("live eval not run")

    out_path = Path("docs/report_numbers.md")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
