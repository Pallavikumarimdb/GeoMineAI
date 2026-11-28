"""Family-level feature registry.

Each family maps one or more layer names (from IOCG_Input_Data.gdb) to an
aggregation rule and mineral-system metadata.  The aggregation rule applies
when multiple tiers exist within the same family:

  - ``sum_clip``: sum of per-cell coverage fractions, clipped to [0, 1].
    Used when tiers are virtually mutually exclusive (T1b, T1c, P2).
  - ``max``:  per-cell maximum coverage fraction.
    Used when tiers may overlap or are nested (S3, D1, D2).
  - ``passthrough``: single-tier family, no aggregation needed.

All raw raster values in [0, 1000] are divided by 1000 to get a [0, 1]
coverage fraction before aggregation.  ``0`` means "no evidence", not nodata.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

AggRule = Literal["sum_clip", "max", "passthrough"]


@dataclass(frozen=True)
class FamilySpec:
    """Metadata and layer membership for one mineral-system family."""

    family: str
    component: Literal["source", "energy", "pathway", "deposition"]
    layers: list[str]  # raster band names inside IOCG_Input_Data.gdb
    agg: AggRule
    evidence_basis: list[str]
    leakage_risk: Literal["low", "possible", "high"]


# ---------------------------------------------------------------------------
# Registry: 18 families, one entry per family
# ---------------------------------------------------------------------------
# Source component (S)
_S1 = FamilySpec(
    family="S1",
    component="source",
    layers=["S1b_norm_int"],  # S1a does not exist in GDB
    agg="passthrough",
    evidence_basis=["geology_mapping"],
    leakage_risk="low",
)
_S2 = FamilySpec(
    family="S2",
    component="source",
    layers=["S2_norm_int"],
    agg="passthrough",
    evidence_basis=["geology_mapping"],
    leakage_risk="possible",
)
_S3 = FamilySpec(
    family="S3",
    component="source",
    # S3a and S3b may overlap geographically → max
    layers=["S3a_norm_int", "S3b_norm_int"],
    agg="max",
    evidence_basis=["geology_mapping"],
    leakage_risk="possible",
)
_S4 = FamilySpec(
    family="S4",
    component="source",
    layers=["S4_norm_int"],
    agg="passthrough",
    evidence_basis=["geology_mapping"],
    leakage_risk="high",
)
_S5 = FamilySpec(
    family="S5",
    component="source",
    layers=["S5_norm_int"],
    agg="passthrough",
    evidence_basis=["geology_mapping"],
    leakage_risk="high",
)
_S6 = FamilySpec(
    family="S6",
    component="source",
    layers=["S6_norm_int"],
    agg="passthrough",
    evidence_basis=["geophysics"],
    leakage_risk="low",
)

# Energy component (D)
_D1 = FamilySpec(
    family="D1",
    component="energy",
    # D1a-c represent the same rock type at different buffer distances → max
    layers=["D1a_norm_int", "D1b_norm_int", "D1c_norm_int"],
    agg="max",
    evidence_basis=["geology_mapping"],
    leakage_risk="possible",
)
_D2 = FamilySpec(
    family="D2",
    component="energy",
    # D2a-d represent the same rock type at different buffer distances → max
    layers=["D2a_norm_int", "D2b_norm_int", "D2c_norm_int", "D2d_norm_int"],
    agg="max",
    evidence_basis=["geology_mapping"],
    leakage_risk="possible",
)
_D3 = FamilySpec(
    family="D3",
    component="energy",
    layers=["D3_norm_int"],
    agg="passthrough",
    evidence_basis=["crustal_model"],
    leakage_risk="low",
)

# Pathway component (P)
_P1 = FamilySpec(
    family="P1",
    component="pathway",
    layers=["P1_norm_int"],
    agg="passthrough",
    evidence_basis=["geology_mapping"],
    leakage_risk="possible",
)
_P2 = FamilySpec(
    family="P2",
    component="pathway",
    # P2a (hanging-wall 75 km) and P2b (footwall 10 km) are geographically
    # mutually exclusive by definition → sum_clip
    layers=["P2a_norm_int", "P2b_norm_int"],
    agg="sum_clip",
    evidence_basis=["crustal_model"],
    leakage_risk="possible",
)
_P3 = FamilySpec(
    family="P3",
    component="pathway",
    layers=["P3_norm_int"],
    agg="passthrough",
    evidence_basis=["crustal_model"],
    leakage_risk="low",
)
_P4 = FamilySpec(
    family="P4",
    component="pathway",
    layers=["P4_norm_int"],
    agg="passthrough",
    evidence_basis=["geophysics"],
    leakage_risk="low",
)

# Deposition component (T)
_T1a = FamilySpec(
    family="T1a",
    component="deposition",
    layers=["T1a_norm_int"],
    agg="passthrough",
    evidence_basis=["geology_mapping"],
    leakage_risk="high",
)
_T1b = FamilySpec(
    family="T1b",
    component="deposition",
    # T1b1-4 represent strictly decreasing susceptibility thresholds; a cell
    # satisfies at most one threshold tier → sum_clip
    layers=["T1b1_norm_int", "T1b2_norm_int", "T1b3_norm_int", "T1b4_norm_int"],
    agg="sum_clip",
    evidence_basis=["geophysics"],
    leakage_risk="possible",
)
_T1c = FamilySpec(
    family="T1c",
    component="deposition",
    # T1c1-4 represent strictly decreasing density thresholds → sum_clip
    layers=["T1c1_norm_int", "T1c2_norm_int", "T1c3_norm_int", "T1c4_norm_int"],
    agg="sum_clip",
    evidence_basis=["geophysics"],
    leakage_risk="possible",
)
_T2 = FamilySpec(
    family="T2",
    component="deposition",
    layers=["T2_norm_int"],
    agg="passthrough",
    evidence_basis=["geophysics"],
    leakage_risk="possible",
)
_T3 = FamilySpec(
    family="T3",
    component="deposition",
    layers=["T3_norm_int"],
    agg="passthrough",
    evidence_basis=["geology_mapping"],
    leakage_risk="high",
)

# Ordered registry — order determines column sequence in features.parquet
FAMILY_REGISTRY: list[FamilySpec] = [
    _S1,
    _S2,
    _S3,
    _S4,
    _S5,
    _S6,
    _D1,
    _D2,
    _D3,
    _P1,
    _P2,
    _P3,
    _P4,
    _T1a,
    _T1b,
    _T1c,
    _T2,
    _T3,
]

FAMILY_BY_NAME: dict[str, FamilySpec] = {f.family: f for f in FAMILY_REGISTRY}

# High-leakage families to exclude in ablation (b)
HIGH_RISK_FAMILIES: frozenset[str] = frozenset(
    f.family for f in FAMILY_REGISTRY if f.leakage_risk == "high"
)

# Low-risk families for ablation (c)
LOW_RISK_FAMILIES: frozenset[str] = frozenset(
    f.family for f in FAMILY_REGISTRY if f.leakage_risk == "low"
)

# Component membership
COMPONENT_FAMILIES: dict[str, list[str]] = {}
for _spec in FAMILY_REGISTRY:
    COMPONENT_FAMILIES.setdefault(_spec.component, []).append(_spec.family)

FAMILY_LABELS: dict[str, str] = {
    "S1": "Evaporite-bearing rocks",
    "S2": "I/A-type felsic rocks",
    "S3": "Mafic-ultramafic rocks",
    "S4": "Fe-oxide-rich metasediments",
    "S5": "Na / Na-Ca alteration",
    "S6": "Metasomatised mantle",
    "D1": "Felsic heat engines",
    "D2": "Mafic heat engines",
    "D3": "Deep mafic crust/underplate",
    "P1": "Mapped faults (2.5 km)",
    "P2": "Crustal domain boundaries",
    "P3": "Lithospheric block boundaries",
    "P4": "High-conductivity pathways",
    "T1a": "Pre/syn-IOCG iron-oxide rocks",
    "T1b": "Magnetite-rich bodies",
    "T1c": "Hematite-rich bodies",
    "T2": "Magnetite-hematite overlap",
    "T3": "Potassic alteration",
}
