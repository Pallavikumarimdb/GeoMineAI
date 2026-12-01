"""Typed Pydantic v2 response and request schemas for the GeoMine API.

Docstrings and field descriptions are written for both human developers and
LLM tool-calling consumers.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ErrorDetail(BaseModel):
    code: str
    message: str
    hint: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HealthResponse(BaseModel):
    """Service liveness and artifact readiness status."""

    status: str = Field(examples=["ok"])
    artifacts_loaded: bool
    model_versions: dict[str, str]
    uptime_s: float


class MetaResponse(BaseModel):
    """Metadata, grid geometry, model registry, validation summaries, and limitations."""

    grid: dict[str, Any]
    sources: list[str]
    licence: str
    models: list[dict[str, str]]
    counts: dict[str, int]
    validation: dict[str, Any]
    limitations: list[str]
    generated_at: str
    config_hash: str


class ComponentScores(BaseModel):
    """Four mineral-system component scores in [0, 1] (rounded to 2 dp)."""

    source: float
    energy: float
    pathway: float
    deposition: float


class CellResponse(BaseModel):
    """Prospectivity score and component breakdown for a single grid cell.

    Never includes Geoscience Australia (GA) comparison values.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "cell_id": "c_375_400",
                "query_lat": -20.70,
                "query_lon": 140.50,
                "cell_lat": -20.7064,
                "cell_lon": 140.4952,
                "score": 48.2,
                "percentile": 95.4,
                "components": {"source": 0.42, "energy": 0.65, "pathway": 0.50, "deposition": 0.35},
                "confidence": "high",
                "model": "baseline",
                "model_version": "1.0.0",
                "model_role": "primary",
            }
        }
    )

    cell_id: str
    query_lat: float
    query_lon: float
    cell_lat: float
    cell_lon: float
    score: float
    percentile: float
    components: ComponentScores
    confidence: Literal["high", "medium", "low"] = Field(
        description=(
            "data-coverage level (which evidence bases support the cell), "
            "NOT statistical confidence or accuracy"
        )
    )
    model: str = Field(
        description=(
            "Model id: 'baseline' (primary) or 'logreg' (an uncalibrated model index "
            "trained on positive-unlabelled data, NOT a probability)"
        )
    )
    model_version: str
    model_role: Literal["primary", "comparator"]


class DriverItem(BaseModel):
    """A feature-family driver or limiting factor.

    For baseline: `lift` and `contribution` equal the non-negative family log-score gain
    above the floor `w_k * ln(eps)` (zero when family value is 0). Limiting factors list
    silent families (value 0) in the lowest-scoring components.
    For logreg: `lift` is logit contribution relative to the regional median.
    """

    text: str
    family: str
    component: str
    lift: float
    contribution: float


class TopContributor(BaseModel):
    """The active feature family with the largest positive gain (or lift for logreg)."""

    family: str
    layer_title: str
    component: str
    text: str


class FamilyContribution(BaseModel):
    """Family-level attribution (log-score gain above floor for baseline; logit term for LR)."""

    family: str
    label: str
    component: str
    contribution: float
    lift: float


class ContributionsBlock(BaseModel):
    """Component-level log terms + floor (if baseline) and per-family contributions.

    Baseline identity: `ln(score / 100) = floor_log_term + sum(family gains)`.
    """

    component_log_terms: dict[str, float] | None = None
    floor_log_term: float | None = None
    intercept: float | None = None
    families: list[FamilyContribution]


class CoverageBlock(BaseModel):
    """Evidence-base coverage and data-completeness flags for a cell."""

    evidence_bases_present: list[str]
    evidence_bases_silent: list[str]
    missing_layers: int
    confidence: Literal["high", "medium", "low"] = Field(
        description=(
            "data-coverage level (which evidence bases support the cell), "
            "NOT statistical confidence or accuracy"
        )
    )
    notes: str


class NearestDeposit(BaseModel):
    """Nearest known IOCG deposit (for display/context only; never a model input)."""

    name: str
    distance_km: float
    type: str


class GAComparisonItem(BaseModel):
    """Post-hoc comparison against one Geoscience Australia prospectivity map."""

    score: float
    percentile: float
    percentile_diff: float
    largest_component_gap: dict[str, Any]


class ExplainResponse(CellResponse):
    """Full per-cell explanation: score, contributions, lifts, coverage, and GA comparison."""

    contributions: ContributionsBlock
    top_contributor: TopContributor
    top_drivers: list[DriverItem]
    limiting_factors: list[DriverItem]
    coverage: CoverageBlock
    nearest_known_deposit: NearestDeposit | None
    caveats: list[str]
    comparison: dict[str, GAComparisonItem]


class TargetItem(BaseModel):
    """A ranked exploration target cell selected with spatial non-maximum suppression."""

    rank: int
    cell_id: str
    district: Literal["Tennant Creek", "Cloncurry-Mount Isa"]
    lat: float
    lon: float
    score: float
    percentile: float
    confidence: Literal["high", "medium", "low"] = Field(
        description=(
            "data-coverage level (which evidence bases support the cell), "
            "NOT statistical confidence or accuracy"
        )
    )
    reason: str
    components: ComponentScores | None = None
    evidence_bases_present: list[str] | None = None
    nearest_known_deposit: NearestDeposit | None
    top_drivers: list[DriverItem]


class TargetsResponse(BaseModel):
    """Ranked list of non-overlapping target cells matching spatial filters."""

    params: dict[str, Any]
    n_returned: int
    districts_represented: list[str]
    message: str | None = None
    targets: list[TargetItem]


class RegionSpec(BaseModel):
    """Region defined either by a WGS84 bbox [minlon, minlat, maxlon, maxlat] or circle."""

    name: str | None = None
    bbox: list[float] | None = Field(default=None, min_length=4, max_length=4)
    lat: float | None = None
    lon: float | None = None
    radius_km: float | None = Field(default=None, ge=1.0, le=500.0)


class CompareRequest(BaseModel):
    """Request body for comparing two geographic regions."""

    region_a: RegionSpec
    region_b: RegionSpec
    model: Literal["baseline", "logreg"] = Field(
        default="baseline",
        description=(
            "Model id: 'baseline' (primary) or 'logreg' (an uncalibrated model index "
            "trained on positive-unlabelled data, NOT a probability)"
        ),
    )


class RegionSummary(BaseModel):
    """Aggregated prospectivity statistics for one geographic region."""

    name: str
    definition: dict[str, Any] | None = None
    n_cells: int
    area_km2: float
    score_mean: float
    score_median: float
    score_p90: float
    score_max: float
    share_in_top_10pct_of_study_area: float
    mean_components: ComponentScores
    n_known_deposits: int
    confidence_shares: dict[str, float]
    common_top_drivers: list[str]
    top_targets: list[TargetItem]


class CompareResponse(BaseModel):
    """Side-by-side comparison of two regions plus numeric differences (A - B)."""

    model: str = Field(
        description=(
            "Model id: 'baseline' (primary) or 'logreg' (an uncalibrated model index "
            "trained on positive-unlabelled data, NOT a probability)"
        )
    )
    region_a: RegionSummary
    region_b: RegionSummary
    difference: dict[str, float]


class PlaceItem(BaseModel):
    name: str
    lat: float
    lon: float
    note: str


class PlacesResponse(BaseModel):
    places: list[PlaceItem]


class LayerItem(BaseModel):
    name: str
    title: str
    description: str
    crs: str | None = None
    bounds: list[list[float]]
    bounds_3857: list[list[float]] | None = None
    legend: str
    palette: list[str] | None = None
    width: int
    height: int


class LayersResponse(BaseModel):
    layers: list[LayerItem]


class SelectedPointContext(BaseModel):
    lat: float
    lon: float


class ChatHistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=12000)


class AskContext(BaseModel):
    selected_point: SelectedPointContext | None = None
    selected_model: Literal["baseline", "logreg"] | None = None
    memory_notes: list[str] | None = Field(default=None, max_length=25)
    previous_chats: list[str] | None = Field(default=None, max_length=10)


class AskRequest(BaseModel):
    conversation_id: str | None = None
    message: str | None = Field(default=None, min_length=1, max_length=1000)
    question: str | None = Field(default=None, min_length=1, max_length=1000)
    context: AskContext | None = None
    history: list[ChatHistoryMessage] | None = Field(default=None, max_length=40)

    def resolved_message(self) -> str:
        text = (self.message or self.question or "").strip()
        if not text:
            raise ValueError("Either 'message' or 'question' must be non-empty.")
        return text


class ToolCallSummary(BaseModel):
    name: str
    arguments: dict[str, Any]
    endpoint: str
    status: int
    duration_ms: float


class GroundednessReport(BaseModel):
    checked: bool
    passed: bool
    n_numbers: int = 0
    ungrounded_numbers: list[str]
    notes: str = ""


class TimingsReport(BaseModel):
    llm_ms: float
    tools_ms: float
    total_ms: float


class AskResponse(BaseModel):
    conversation_id: str
    answer: str
    tool_calls: list[ToolCallSummary]
    groundedness: GroundednessReport
    model: str = Field(
        description=(
            "Model id: 'baseline' (primary) or 'logreg' (an uncalibrated model index "
            "trained on positive-unlabelled data, NOT a probability)"
        )
    )
    timings: TimingsReport
