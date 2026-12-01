"""Inventory of Geoscience Australia GDB layers, shapefiles, and Appendix A Excel."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from geomine.cache import compute_step_key, is_step_cached, write_step_cache
from geomine.config import LayerEntry, load_config
from geomine.io.download import find_all_gdb_paths
from geomine.io.gdb import LayerMetadata, inspect_all_gdb_layers, inspect_zip_shapefiles

_HIGH_LEAKAGE_LAYERS = frozenset({"s4", "s5", "t1a", "t3"})
_POSSIBLE_LEAKAGE_LAYERS = frozenset(
    {
        "p1",
        "p2a",
        "p2b",
        "s2",
        "s3a",
        "s3b",
        "t1b1",
        "t1b2",
        "t1b3",
        "t1b4",
        "t1c1",
        "t1c2",
        "t1c3",
        "t1c4",
        "t2",
        "d1a",
        "d1b",
        "d1c",
        "d2a",
        "d2b",
        "d2c",
        "d2d",
    }
)
_EVIDENCE_BASIS: dict[str, str] = {
    "s1b": "geology_mapping",
    "s2": "geology_mapping",
    "s3a": "geology_mapping",
    "s3b": "geology_mapping",
    "s4": "geology_mapping",
    "s5": "geology_mapping",
    "s6": "geophysics",
    "d1a": "geology_mapping",
    "d1b": "geology_mapping",
    "d1c": "geology_mapping",
    "d2a": "geology_mapping",
    "d2b": "geology_mapping",
    "d2c": "geology_mapping",
    "d2d": "geology_mapping",
    "d3": "crustal_model",
    "p1": "geology_mapping",
    "p2a": "crustal_model",
    "p2b": "crustal_model",
    "p3": "crustal_model",
    "p4": "geophysics",
    "t1a": "geology_mapping",
    "t1b1": "geophysics",
    "t1b2": "geophysics",
    "t1b3": "geophysics",
    "t1b4": "geophysics",
    "t1c1": "geophysics",
    "t1c2": "geophysics",
    "t1c3": "geophysics",
    "t1c4": "geophysics",
    "t2": "geophysics",
    "t3": "geology_mapping",
}


def load_criteria_table(raw_dir: Path) -> list[dict[str, str]]:
    """Load criterion codes, dataset names, and descriptions from GA Criteria Table."""
    matches = list(raw_dir.rglob("IOCG Assessment Criteria Table.xlsx"))
    if not matches:
        return []
    df = pd.read_excel(matches[0], sheet_name="TISA IOCG ASSESSMENT", header=None)
    rows: list[dict[str, str]] = []
    for _, row in df.iterrows():
        ds = str(row.iloc[3]).strip() if pd.notna(row.iloc[3]) else ""
        mappable = str(row.iloc[7]).replace("\n", " ").strip() if pd.notna(row.iloc[7]) else ""
        if ds and ds != "Dataset_name":
            rows.append(
                {
                    "raw_code": ds,
                    "code": ds.lstrip("^*").lower(),
                    "mappable": mappable,
                }
            )
    return rows


def infer_family(layer_name: str) -> str:
    """Map a layer name to its mineral-system criterion family (e.g. T1b1 -> T1b, T1a -> T1a)."""
    code = layer_name.removesuffix("_norm_int")
    if code.lower() == "t1a":
        return "T1a"
    m = re.match(r"^(T1[bc])\d+$", code, flags=re.IGNORECASE)
    if m:
        return m.group(1)
    m2 = re.match(r"^([SDPT]\d+)[a-z]$", code, flags=re.IGNORECASE)
    if m2:
        return m2.group(1)
    return code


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
    """Propose a role, family, leakage risk, and component from GA metadata."""
    name_l = layer.name.lower()
    criteria_desc = criteria_desc or {}
    source_gdb = layer.source_gdb or gdb_name
    family = infer_family(layer.name)

    if layer.status != "ok":
        return LayerEntry(
            role="unusable",
            source_gdb=source_gdb,
            family=family,
            confidence="high",
            reason=f"Failed to open layer: {layer.error}",
        )

    if "blank" in name_l:
        return LayerEntry(
            role="grid_template",
            source_gdb=source_gdb,
            family="footprint_mask",
            leakage_risk="low",
            confidence="high",
            reason="Constant=1 footprint_mask / grid_template in IOCG_Input_Data.gdb.",
            notes=f"Extent={layer.extent}, res={layer.resolution}, crs={layer.crs}",
        )

    if layer.name == "TISA_Investigation_Area":
        return LayerEntry(
            role="reference_boundary",
            source_gdb=source_gdb,
            family="boundary",
            leakage_risk="low",
            confidence="high",
            reason="Study area focus polygon (Minerals FutureX); reference boundary only.",
            notes="Area 445,707 km2 (58.2% of Blank_raster footprint); read from zip.",
        )

    leakage_terms = ("deposit", "occurrence", "minocc", "prospect", "mine", "training")
    if any(t in name_l for t in leakage_terms):
        return LayerEntry(
            role="possible_leakage",
            source_gdb=source_gdb,
            family=family,
            leakage_risk="high",
            confidence="high",
            reason="References deposits/occurrences/training; exclude to prevent leakage.",
        )

    if name_l.startswith("iocg_final"):
        return LayerEntry(
            role="ga_baseline_comprehensive",
            source_gdb=source_gdb,
            family="IOCG_Final",
            leakage_risk="possible",
            confidence="high",
            reason="GA Comprehensive assessment output (comparison baseline only).",
        )

    if name_l.startswith("iocg_c"):
        return LayerEntry(
            role="ga_baseline_consistent",
            source_gdb=source_gdb,
            family="IOCG_C",
            leakage_risk="possible",
            confidence="high",
            reason="GA Coverage/Consistent assessment output (comparison baseline only).",
        )

    code = name_l.removesuffix("_norm_int")
    desc = criteria_desc.get(code, "")
    desc_suffix = f" ({desc})" if desc else ""
    if code in _HIGH_LEAKAGE_LAYERS:
        leak_risk = "high"
    elif code in _POSSIBLE_LEAKAGE_LAYERS:
        leak_risk = "possible"
    else:
        leak_risk = "low"
    ev_basis = _EVIDENCE_BASIS.get(code, "")

    comp_map = {"s": "source", "d": "energy", "p": "pathway", "t": "deposition"}
    comp = comp_map.get(code[:1])
    if comp is not None:
        return LayerEntry(
            role="feature_candidate",
            source_gdb=source_gdb,
            family=family,
            component=comp,  # type: ignore[arg-type]
            evidence_basis=ev_basis,  # type: ignore[arg-type]
            leakage_risk=leak_risk,  # type: ignore[arg-type]
            confidence="high",
            reason=f"GA {comp.title()} criterion{desc_suffix}",
        )

    return LayerEntry(
        role="feature_candidate",
        source_gdb=source_gdb,
        family=family,
        component="deposition",
        leakage_risk="low",
        confidence="low",
        reason=f"Unclassified spatial layer{desc_suffix}; verify at Gate 1.",
    )


def _format_inventory_md(
    layers: list[LayerMetadata],
    errors: dict[str, str],
    missing_criteria: list[dict[str, str]],
    excel_info: dict[str, Any],
    proposed_roles: dict[str, LayerEntry],
) -> str:
    rasters = [lyr for lyr in layers if lyr.kind == "raster"]
    n_in = sum(1 for lyr in rasters if lyr.source_gdb == "IOCG_Input_Data.gdb")
    n_ga = sum(1 for lyr in rasters if lyr.source_gdb == "IOCG_Prospectivity.gdb")
    vectors = [lyr for lyr in layers if lyr.kind == "vector"]
    lines = [
        "# GeoMine Data Inventory",
        "",
        f"Discovered **{len(rasters)} rasters** ({n_in} inputs + {n_ga} GA outputs), "
        f"**{len(vectors)} vector shapefile** (from `IOCG_Prospectivity.zip`), "
        f"and **{len(errors)} expected OGR listing notes**.",
        "",
        "## 1. Zero-Value vs Nodata Interpretation",
        "",
        "- In `IOCG_Input_Data.gdb`, all 32 rasters have `nodata=None` (`% nodata = 0.0%`).",
        "- **`0` means 'no evidence / criterion absent'** (outside a fault buffer or rock unit),",
        "  NOT missing data. `Blank_raster` (`int8`, `1` everywhere) is the footprint mask.",
        "- In `IOCG_Prospectivity.gdb`, `nodata ≈ 3.4e38` (must be masked before any aggregation).",
        "",
        "## 2. Vector Layers",
        "",
        "| Source | Layer | Geom | CRS | Rows | Fields | Role |",
        "|---|---|---|---|---|---|---|",
    ]
    for lyr in vectors:
        role = proposed_roles.get(lyr.name)
        f_str = ", ".join(f"`{k}`" for k in (lyr.fields or {}))
        lines.append(
            f"| `{lyr.source_gdb}` | `{lyr.name}` | {lyr.geometry_type} | "
            f"{lyr.crs} | {lyr.row_count} | {f_str} | `{role.role if role else '-'}` |"
        )

    if errors:
        lines.extend(["", "### Inventory Errors (recorded, not added to `layers.yaml`)", ""])
        for k, msg in errors.items():
            lines.append(f"- **`{k}`**: {msg}")

    lines.extend(
        [
            "",
            "## 3. Raster Layers & Statistics (windowed read)",
            "",
            "| GDB | Layer | Family | Role | Dtype | Nodata | Min | Max | %0 | Uniq | Top-5 (%) |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
    )
    for lyr in rasters:
        role = proposed_roles.get(lyr.name)
        vmin = f"{lyr.value_range[0]:.3g}" if lyr.value_range else "-"
        vmax = f"{lyr.value_range[1]:.3g}" if lyr.value_range else "-"
        pct0 = f"{lyr.pct_zero:.1f}%" if lyr.pct_zero is not None else "-"
        nd_str = f"{lyr.nodata:.2e}" if isinstance(lyr.nodata, float) else str(lyr.nodata)
        top5 = ", ".join(f"{v}({p}%)" for v, p in (lyr.top5_values or [])) or "-"
        lines.append(
            f"| `{lyr.source_gdb}` | `{lyr.name}` | `{role.family if role else '-'}` | "
            f"`{role.role if role else '-'}` | {lyr.dtype or '-'} | `{nd_str}` | "
            f"{vmin} | {vmax} | {pct0} | {lyr.n_unique_capped or '-'} | {top5} |"
        )

    lines.extend(["", "## 4. Missing Criteria from `IOCG Assessment Criteria Table.xlsx`", ""])
    if missing_criteria:
        for mc in missing_criteria:
            lines.append(f"- `{mc['raw_code']}`: {mc['mappable']}")
    else:
        lines.append("- None missing.")

    lines.extend(["", "## 5. Excel Deposit Compilation (`149917_01_1.xlsx`)", ""])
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
    """Inspect all GDBs, ZIP shapefiles, and Excel; write inventory & `config/layers.yaml`."""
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

    criteria_rows = load_criteria_table(raw_dir)
    criteria_desc = {r["code"]: r["mappable"] for r in criteria_rows}

    all_layers: list[LayerMetadata] = []
    all_errors: dict[str, str] = {}
    for gdb_path in gdb_paths:
        print(f"[inventory] Inspecting GDB: {gdb_path.name}")
        layers, errs = inspect_all_gdb_layers(gdb_path, compute_stats=True)
        all_layers.extend(layers)
        all_errors.update(errs)

    zip_vecs = inspect_zip_shapefiles(raw_dir)
    all_layers.extend(zip_vecs)

    present_codes = {lyr.name.lower().removesuffix("_norm_int") for lyr in all_layers}
    missing_criteria = [r for r in criteria_rows if r["code"] not in present_codes]

    print(f"[inventory] Inspecting Excel: {xlsx_path.name}")
    excel_info = inspect_excel_workbook(xlsx_path)

    proposed_roles: dict[str, LayerEntry] = {}
    for lyr in all_layers:
        proposed_roles[lyr.name] = propose_layer_role(
            lyr, gdb_name=lyr.source_gdb, criteria_desc=criteria_desc
        )

    cfg.paths.artifacts_dir.mkdir(parents=True, exist_ok=True)
    cfg.paths.docs_dir.mkdir(parents=True, exist_ok=True)

    payload = {
        "gdb_paths": [p.name for p in gdb_paths],
        "layers": [lyr.to_dict() for lyr in all_layers],
        "inventory_errors": all_errors,
        "missing_criteria": missing_criteria,
        "excel": excel_info,
        "proposed_roles": {k: v.model_dump() for k, v in proposed_roles.items()},
    }
    inv_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    inv_md.write_text(
        _format_inventory_md(all_layers, all_errors, missing_criteria, excel_info, proposed_roles),
        encoding="utf-8",
    )

    if force or not cfg.layers.layers:
        yaml_payload: dict[str, Any] = {
            "inventory_errors": all_errors,
            "layers": {
                name: entry.model_dump(exclude_none=True) for name, entry in proposed_roles.items()
            },
        }
        if cfg.layers.driver_templates:
            yaml_payload["driver_templates"] = cfg.layers.driver_templates
        layers_yaml.write_text(
            "# Proposed layer roles (review and confirm at Gate 1)\n"
            + yaml.safe_dump(yaml_payload, sort_keys=False),
            encoding="utf-8",
        )
        print(f"[inventory] Wrote proposed roles to {layers_yaml}")

    write_step_cache(cache_dir, "inventory", step_key)
    print(f"[inventory] Wrote {inv_json} and {inv_md}")
