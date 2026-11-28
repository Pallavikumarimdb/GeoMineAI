"""Configuration loading and validation using Pydantic v2 and YAML."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator


def find_repo_root(start: Path | None = None) -> Path:
    """Walk up from `start` (or CWD) to find the workspace root containing `pyproject.toml`."""
    cur = (start or Path.cwd()).resolve()
    for candidate in [cur, *cur.parents]:
        if (candidate / "pyproject.toml").exists() and (candidate / "config").is_dir():
            return candidate
    return cur


class PathsConfig(BaseModel):
    """Resolved workspace directory paths."""

    root: Path = Field(default_factory=find_repo_root)
    config_dir: Path | None = None
    data_dir: Path | None = None
    artifacts_dir: Path | None = None
    docs_dir: Path | None = None

    @model_validator(mode="after")
    def _resolve_dirs(self) -> PathsConfig:
        self.config_dir = self.config_dir or Path(
            os.environ.get("GEOMINE_CONFIG_DIR", self.root / "config")
        )
        self.data_dir = self.data_dir or Path(
            os.environ.get("GEOMINE_DATA_DIR", self.root / "data")
        )
        self.artifacts_dir = self.artifacts_dir or Path(
            os.environ.get("GEOMINE_ARTIFACTS_DIR", self.root / "artifacts")
        )
        self.docs_dir = self.docs_dir or (self.root / "docs")
        if not self.config_dir.is_absolute():
            self.config_dir = self.root / self.config_dir
        if not self.data_dir.is_absolute():
            self.data_dir = self.root / self.data_dir
        if not self.artifacts_dir.is_absolute():
            self.artifacts_dir = self.root / self.artifacts_dir
        return self

    @property
    def raw_dir(self) -> Path:
        assert self.data_dir is not None
        return self.data_dir / "raw"

    @property
    def interim_dir(self) -> Path:
        assert self.data_dir is not None
        return self.data_dir / "interim"


class StudyAreaConfig(BaseModel):
    """Bounding box in source geographic CRS (GDA94, EPSG:4283)."""

    lon_min: float
    lon_max: float
    lat_min: float
    lat_max: float


class GridConfig(BaseModel):
    """Grid and spatial CV block configuration."""

    study_area: StudyAreaConfig
    crs_metric: str = "EPSG:3577"
    crs_source: str = "EPSG:4283"
    cell_size_m: int = Field(default=5000, gt=0)
    block_size_m: int = Field(default=100000, ge=50000)

    @field_validator("crs_metric")
    @classmethod
    def _check_metric_crs(cls, v: str) -> str:
        if v.upper() != "EPSG:3577":
            raise ValueError(f"Metric CRS must be EPSG:3577 (Australian Albers), got {v}")
        return v


class LabelsConfig(BaseModel):
    """Deposit-type filtering configuration."""

    target_name: str = "IOCG"
    included_types: list[str] = Field(default_factory=list)
    excluded_types: list[str] = Field(default_factory=list)
    notes: str = ""


LayerRole = Literal[
    "feature_candidate",
    "ga_baseline_comprehensive",
    "ga_baseline_consistent",
    "ga_baseline_output",
    "grid_template",
    "possible_leakage",
    "label_source",
    "unusable",
]
MineralComponent = Literal["source", "energy", "pathway", "deposition"]

GA_BASELINE_ROLES: frozenset[str] = frozenset(
    {"ga_baseline_output", "ga_baseline_comprehensive", "ga_baseline_consistent"}
)


class LayerEntry(BaseModel):
    """Role assignment for a single geodatabase layer."""

    role: LayerRole
    source_gdb: str = ""
    family: str = ""
    component: MineralComponent | None = None
    leakage_risk: Literal["low", "possible"] = "low"
    confidence: Literal["high", "medium", "low"] = "medium"
    reason: str = ""
    notes: str = ""


class LayersConfig(BaseModel):
    """Mapping from layer name to its assigned role."""

    layers: dict[str, LayerEntry] = Field(default_factory=dict)
    inventory_errors: dict[str, str] = Field(default_factory=dict)


class BaselineWeightsConfig(BaseModel):
    """Component weights for the transparent baseline model."""

    weights: dict[MineralComponent, float]
    eps: float = Field(default=0.01, gt=0, lt=1)

    @model_validator(mode="after")
    def _check_sum(self) -> BaselineWeightsConfig:
        total = sum(self.weights.values())
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"Baseline weights must sum to 1.0, got {total}")
        return self


class GeoMineConfig(BaseModel):
    """Top-level configuration aggregated from `/config/*.yaml`."""

    paths: PathsConfig
    grid: GridConfig
    labels: LabelsConfig
    layers: LayersConfig
    baseline_weights: BaselineWeightsConfig

    def config_hash(self) -> str:
        """Return a short deterministic hash of all loaded config values."""
        payload = self.model_dump_json(exclude={"paths"})
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _load_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data or {}


def load_config(root: Path | None = None) -> GeoMineConfig:
    """Load all YAML configs from `<root>/config/`."""
    paths = PathsConfig(root=root or find_repo_root())
    assert paths.config_dir is not None
    return GeoMineConfig(
        paths=paths,
        grid=GridConfig(**_load_yaml(paths.config_dir / "grid.yaml")),
        labels=LabelsConfig(**_load_yaml(paths.config_dir / "labels.yaml")),
        layers=LayersConfig(**_load_yaml(paths.config_dir / "layers.yaml")),
        baseline_weights=BaselineWeightsConfig(
            **_load_yaml(paths.config_dir / "baseline_weights.yaml")
        ),
    )
