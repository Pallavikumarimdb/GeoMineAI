"""Inventory of Geoscience Australia GDB layers and Appendix A Excel workbook."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from geomine.cache import compute_step_key, is_step_cached, write_step_cache
from geomine.config import LayerEntry, load_config
from geomine.io.download import find_all_gdb_paths
from geomine.io.gdb import LayerMetadata, inspect_all_gdb_layers


def load_criteria_descriptions(raw_dir: Path) -> dict[str, str]:
    """Load official GA criterion descriptions from `IOCG Assessment Criteria Table.xlsx`."""
    matches = list(raw_dir.rglob("IOCG Assessment Criteria Table.xlsx"))
    if not matches:
        return {}
    df = pd.read_excel(matches[0], sheet_name="TISA IOCG ASSESSMENT", header=None)
    desc: dict[str, str] = {}
    for _, row in df.iterrows():
        ds = str(row.iloc[3]).strip() if pd.notna(row.iloc[3]) else ""
        mappable = str(row.iloc[7]).replace("\n", " ").strip() if pd.notna(row.iloc[7]) else ""
        if ds and mappable and ds != "Dataset_name":
            desc[ds.lstrip("^*").lower()] = mappable
    return desc


def inspect_excel_workbook(xlsx_path: Path) -> dict[str, Any]:
    """Inspect sheet names, columns, row counts, and deposit-type values in Appendix A."""
    xl = pd.ExcelFile(xlsx_path, engine="openpyxl")
    sheets: dict[str, Any] = {}
    for sheet in xl.sheet_names:
        df = pd.read_excel(xl, sheet_name=sheet)
        type_cols: dict[str, list[str]] = {}
        for col in df.columns:
            col_l = str(col).lower()
            if any(k in col_l for k in ("type", "class", "model", "style", "iocg", "commodity")):
                uniq = sorted(df[col].dropna().astype(str).unique().tolist())
                type_cols[str(col)] = uniq[:100]
        sheets[sheet] = {
            "row_count": int(len(df)),
            "columns": [str(c) for c in df.columns],
            "candidate_type_values": type_cols,
        }
    return {"path": str(xlsx_path.name), "sheets": sheets}


def propose_layer_role(
    layer: LayerMetadata,
    gdb_name: str = "",
    criteria_desc: dict[str, str] | None = None,
) -> LayerEntry:
    """Propose a role and mineral-system component from GA metadata and layer name."""
    name_l = layer.name.lower()
    criteria_desc = criteria_desc or {}

    if layer.status != "ok":
        return LayerEntry(
            role="unusable",
            confidence="high",
            reason=f"Failed to open layer: {layer.error}",
        )

    if "blank" in name_l:
        return LayerEntry(
            role="unusable",
            confidence="high",
            reason="Empty/blank template raster in IOCG_Input_Data.gdb.",
        )

    # Leakage check: layers derived from known deposits or mineral occurrences
    leakage_terms = ("deposit", "occurrence", "minocc", "prospect", "mine", "training")
    if any(t in name_l for t in leakage_terms):
        return LayerEntry(
            role="possible_leakage",
            confidence="high",
            reason="Layer references deposits/occurrences/training; exclude to prevent leakage.",
        )

    # Everything in IOCG_Prospectivity.gdb is GA's own component/final potential map
    if "prospectivity" in gdb_name.lower() or name_l.startswith("iocg_"):
        return LayerEntry(
            role="ga_baseline_output",
            confidence="high",
            reason="GA potential/component map in IOCG_Prospectivity.gdb (baseline only).",
        )

    # Match GA criterion codes (S*=source, D*=energy/driver, P*=pathway, T*=deposition)
    code = name_l.removesuffix("_norm_int")
    desc = criteria_desc.get(code, "")
    desc_suffix = f" ({desc})" if desc else ""

    if code.startswith("s"):
        return LayerEntry(
            role="feature_candidate",
            component="source",
            confidence="high",
            reason=f"GA Source criterion{desc_suffix}",
        )
    if code.startswith("d"):
        return LayerEntry(
            role="feature_candidate",
            component="energy",
            confidence="high",
            reason=f"GA Energy/Driver criterion{desc_suffix}",
        )
    if code.startswith("p"):
        return LayerEntry(
            role="feature_candidate",
            component="pathway",
            confidence="high",
            reason=f"GA Pathway criterion{desc_suffix}",
        )
    if code.startswith("t"):
        return LayerEntry(
            role="feature_candidate",
            component="deposition",
            confidence="high",
            reason=f"GA Deposition/Trap criterion{desc_suffix}",
        )

    return LayerEntry(
        role="feature_candidate",
        component="deposition",
        confidence="low",
        reason=f"Unclassified spatial layer{desc_suffix}; verify at Gate 1.",
    )


def _format_inventory_md(
    gdb_layers: list[tuple[str, LayerMetadata]],
    excel_info: dict[str, Any],
    proposed_roles: dict[str, LayerEntry],
) -> str:
    n_gdbs = len({g for g, _ in gdb_layers})
    lines = [
        "# GeoMine Data Inventory",
        "",
        f"Discovered {len(gdb_layers)} layers across {n_gdbs} geodatabases.",
        "",
        "## 1. Geodatabase Layers",
        "",
        "| GDB | Layer | Kind | CRS | Resolution / Rows | Status | Role | Component | Confidence |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for gdb_name, lyr in gdb_layers:
        key = lyr.name if lyr.name != "<pyogrio.list_layers>" else f"{gdb_name}::{lyr.name}"
        role = proposed_roles.get(key)
        role_str = role.role if role else "-"
        comp_str = role.component or "-" if role else "-"
        conf_str = role.confidence if role else "-"
        res_or_rows = (
            f"{lyr.resolution[0]:.4g}x{lyr.resolution[1]:.4g} ({lyr.shape[0]}x{lyr.shape[1]})"
            if lyr.resolution and lyr.shape
            else (str(lyr.row_count) if lyr.row_count is not None else "-")
        )
        lines.append(
            f"| `{gdb_name}` | `{lyr.name}` | {lyr.kind} | "
            f"{lyr.crs or '-'} | {res_or_rows} | {lyr.status} | "
            f"`{role_str}` | {comp_str} | {conf_str} |"
        )

    lines.extend(["", "## 2. Layer Details (Extent, Nodata, Notes)", ""])
    for gdb_name, lyr in gdb_layers:
        key = lyr.name if lyr.name != "<pyogrio.list_layers>" else f"{gdb_name}::{lyr.name}"
        role = proposed_roles.get(key)
        lines.append(f"### `{gdb_name}` :: `{lyr.name}` ({lyr.kind})")
        if lyr.error:
            lines.append(f"- **Error**: {lyr.error}")
        if lyr.extent:
            lines.append(f"- **Extent**: {lyr.extent}")
        if lyr.nodata is not None:
            lines.append(f"- **Nodata**: `{lyr.nodata}`")
        if lyr.fields:
            field_str = ", ".join(f"`{k}` ({v})" for k, v in lyr.fields.items())
            lines.append(f"- **Fields**: {field_str}")
        if role:
            lines.append(
                f"- **Proposed**: `{role.role}` ({role.component or 'n/a'}) — {role.reason}"
            )
        lines.append("")

    lines.extend(["## 3. Excel Deposit Compilation (`149917_01_1.xlsx`)", ""])
    for sheet_name, info in excel_info.get("sheets", {}).items():
        lines.append(f"### Sheet: `{sheet_name}` ({info['row_count']} rows)")
        cols_preview = ", ".join(f"`{c}`" for c in info["columns"][:20])
        lines.append(f"- **Columns ({len(info['columns'])})**: {cols_preview} ...")
        for col, vals in info.get("candidate_type_values", {}).items():
            vals_preview = ", ".join(f"`{v}`" for v in vals[:30])
            lines.append(f"- **Unique `{col}` ({len(vals)} shown)**: {vals_preview}")
        lines.append("")

    return "\n".join(lines)


def run_inventory(force: bool = False) -> None:
    """Inspect all GDBs and Excel workbook, write inventory artifacts and `config/layers.yaml`."""
    cfg = load_config()
    raw_dir = cfg.paths.raw_dir
    gdb_paths = find_all_gdb_paths(raw_dir)
    if not gdb_paths:
        raise FileNotFoundError(f"No .gdb found in {raw_dir}. Run `geomine download` first.")
    xlsx_path = raw_dir / "149917_01_1.xlsx"
    if not xlsx_path.exists():
        raise FileNotFoundError(f"Missing {xlsx_path}. Run `geomine download` first.")

    assert cfg.paths.artifacts_dir is not None
    assert cfg.paths.docs_dir is not None
    assert cfg.paths.config_dir is not None

    inv_json = cfg.paths.artifacts_dir / "inventory.json"
    inv_md = cfg.paths.docs_dir / "inventory.md"
    layers_yaml = cfg.paths.config_dir / "layers.yaml"
    cache_dir = cfg.paths.interim_dir / ".cache"

    step_key = compute_step_key(
        cfg.config_hash(), [xlsx_path], extra=",".join(str(p) for p in gdb_paths)
    )
    if is_step_cached(cache_dir, "inventory", step_key, [inv_json, inv_md], force=force):
        print("[inventory] Cached inventory is up to date.")
        return

    criteria_desc = load_criteria_descriptions(raw_dir)
    gdb_layers: list[tuple[str, LayerMetadata]] = []
    for gdb_path in gdb_paths:
        print(f"[inventory] Inspecting GDB: {gdb_path.name}")
        for lyr in inspect_all_gdb_layers(gdb_path):
            gdb_layers.append((gdb_path.name, lyr))
    print(f"[inventory] Found {len(gdb_layers)} total entries across {len(gdb_paths)} GDBs.")

    print(f"[inventory] Inspecting Excel: {xlsx_path.name}")
    excel_info = inspect_excel_workbook(xlsx_path)

    proposed_roles: dict[str, LayerEntry] = {}
    for gdb_name, lyr in gdb_layers:
        key = lyr.name if lyr.name != "<pyogrio.list_layers>" else f"{gdb_name}::{lyr.name}"
        proposed_roles[key] = propose_layer_role(
            lyr, gdb_name=gdb_name, criteria_desc=criteria_desc
        )

    cfg.paths.artifacts_dir.mkdir(parents=True, exist_ok=True)
    cfg.paths.docs_dir.mkdir(parents=True, exist_ok=True)

    payload = {
        "gdb_paths": [p.name for p in gdb_paths],
        "layers": [{"gdb": g, **lyr.to_dict()} for g, lyr in gdb_layers],
        "excel": excel_info,
        "proposed_roles": {k: v.model_dump() for k, v in proposed_roles.items()},
    }
    inv_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    inv_md.write_text(
        _format_inventory_md(gdb_layers, excel_info, proposed_roles),
        encoding="utf-8",
    )

    if force or not cfg.layers.layers:
        yaml_payload = {
            "layers": {
                name: entry.model_dump(exclude_none=True) for name, entry in proposed_roles.items()
            }
        }
        layers_yaml.write_text(
            "# Proposed layer roles (review and confirm at Gate 1)\n"
            + yaml.safe_dump(yaml_payload, sort_keys=False),
            encoding="utf-8",
        )
        print(f"[inventory] Wrote proposed roles to {layers_yaml}")

    write_step_cache(cache_dir, "inventory", step_key)
    print(f"[inventory] Wrote {inv_json} and {inv_md}")
