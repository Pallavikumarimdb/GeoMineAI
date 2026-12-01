"""Prospectivity query, explanation, targeting, and region-comparison logic."""

from __future__ import annotations

from collections import Counter
from typing import Any

import numpy as np

from geomine_api.errors import APIError, validate_lonlat_in_bbox
from geomine_api.geo import lonlat_to_metric
from geomine_api.schemas import (
    CellResponse,
    CompareRequest,
    CompareResponse,
    ComponentScores,
    ContributionsBlock,
    CoverageBlock,
    DriverItem,
    ExplainResponse,
    FamilyContribution,
    GAComparisonItem,
    NearestDeposit,
    RegionSpec,
    RegionSummary,
    TargetItem,
    TargetsResponse,
    TopContributor,
)
from geomine_api.store import COMPONENTS, EVIDENCE_BASES, ArtifactStore


def _validate_model(model: str) -> str:
    if model not in ("baseline", "logreg"):
        raise APIError(
            422,
            "unknown_model",
            f"Unknown model '{model}'.",
            hint="Use 'baseline' (primary) or 'logreg' (comparator).",
        )
    return model


def _model_arrays(
    store: ArtifactStore, model: str
) -> tuple[
    np.ndarray,
    np.ndarray,
    np.ndarray,
    list[str],
    np.ndarray,
    np.ndarray,
    np.ndarray,
    str,
    str,
]:
    if model == "baseline":
        return (
            store.bl_score,
            store.bl_pct,
            store.bl_comps,
            store.bl_families,
            store.bl_contribs,
            store.bl_lifts,
            store.bl_top_driver_fam,
            "1.0.0",
            "primary",
        )
    return (
        store.lr_score,
        store.lr_pct,
        store.lr_comps,
        store.lr_families,
        store.lr_contribs,
        store.lr_lifts,
        store.lr_top_driver_fam,
        "1.0.0",
        "comparator",
    )


def _lookup_valid_idx(store: ArtifactStore, lat: float, lon: float) -> int:
    bounds = store.meta["grid"]["bounds_wgs84"]
    validate_lonlat_in_bbox(lat, lon, bounds)
    xm, ym = lonlat_to_metric(lon, lat)
    idx = store.lookup_cell_xy(xm, ym)
    if idx < 0:
        raise APIError(
            404,
            "no_data_at_location",
            f"No valid study-area cell at (lat={lat}, lon={lon}).",
            hint="The point is inside the bounding box but outside the valid raster footprint.",
        )
    return idx


def _drivers_and_limits(
    store: ArtifactStore,
    families: list[str],
    lifts_row: np.ndarray,
    contribs_row: np.ndarray,
    *,
    model: str = "baseline",
    fam_values_row: np.ndarray | None = None,
    comps_row: np.ndarray | None = None,
) -> tuple[TopContributor, list[DriverItem], list[DriverItem]]:
    if model == "baseline" and fam_values_row is not None:
        active_idx = [
            int(j)
            for j in np.argsort(lifts_row)[::-1]
            if fam_values_row[j] > 0.0 and lifts_row[j] > 1e-12
        ][:3]
        top_drivers = [
            DriverItem(
                text=f"{store.driver_template(families[j])} (+{float(lifts_row[j]):.3f})",
                family=families[j],
                component=store.family_component(families[j]),
                lift=round(float(lifts_row[j]), 4),
                contribution=round(float(contribs_row[j]), 4),
            )
            for j in active_idx
        ]
        if top_drivers:
            best_j = active_idx[0]
            top_contrib = TopContributor(
                family=families[best_j],
                layer_title=store.family_label(families[best_j]),
                component=store.family_component(families[best_j]),
                text=top_drivers[0].text,
            )
        else:
            top_contrib = TopContributor(
                family="none",
                layer_title="None",
                component="none",
                text="No active drivers (all families have value 0)",
            )

        limiting: list[DriverItem] = []
        if comps_row is not None:
            comp_order = np.argsort(comps_row)
            comps_added = 0
            for ck in comp_order:
                cname = COMPONENTS[int(ck)]
                cval = float(comps_row[int(ck)])
                if cval >= 1.0:
                    continue
                silent_idxs = [
                    j
                    for j, fam in enumerate(families)
                    if store.family_component(fam) == cname and fam_values_row[j] <= 0.0
                ]
                if not silent_idxs:
                    continue
                for j in silent_idxs:
                    limiting.append(
                        DriverItem(
                            text=(
                                f"{store.driver_template(families[j])} "
                                f"(silent: value 0; {cname}={cval:.2f})"
                            ),
                            family=families[j],
                            component=cname,
                            lift=0.0,
                            contribution=0.0,
                        )
                    )
                comps_added += 1
                if comps_added >= 2:
                    break
        return top_contrib, top_drivers, limiting

    # Logreg comparator: median-centered logit lift
    top_idx = list(np.argsort(lifts_row)[::-1][:3])
    neg_idx = [j for j in np.argsort(lifts_row) if lifts_row[j] < -1e-6][:3]

    def _driver_text(j: int) -> str:
        tmpl = store.driver_template(families[j])
        lift_val = float(lifts_row[j])
        if lift_val < -1e-6:
            return f"{tmpl} (below typical, {lift_val:+.3f})"
        if lift_val <= 1e-6:
            return f"{tmpl} (typical, {lift_val:+.3f})"
        return f"{tmpl} ({lift_val:+.3f})"

    top_drivers = [
        DriverItem(
            text=_driver_text(j),
            family=families[j],
            component=store.family_component(families[j]),
            lift=round(float(lifts_row[j]), 4),
            contribution=round(float(contribs_row[j]), 4),
        )
        for j in top_idx
    ]
    limiting = [
        DriverItem(
            text=_driver_text(j),
            family=families[j],
            component=store.family_component(families[j]),
            lift=round(float(lifts_row[j]), 4),
            contribution=round(float(contribs_row[j]), 4),
        )
        for j in neg_idx
    ]
    top_contrib: TopContributor | None = None
    if len(top_idx) > 0:
        best_j = top_idx[0]
        top_contrib = TopContributor(
            family=families[best_j],
            layer_title=store.family_label(families[best_j]),
            component=store.family_component(families[best_j]),
            text=_driver_text(best_j),
        )
    return top_contrib, top_drivers, limiting


def _nearest_deposit(store: ArtifactStore, idx: int) -> NearestDeposit | None:
    if store.deposit_tree is None or not store.deposits:
        return None
    dist_m, dep_i = store.deposit_tree.query([store.x_m[idx], store.y_m[idx]], k=1)
    d = store.deposits[int(dep_i)]
    return NearestDeposit(
        name=d["name"],
        distance_km=round(float(dist_m / 1000.0), 2),
        type=d["type"],
    )


def _build_cell_response(
    store: ArtifactStore, idx: int, lat: float, lon: float, model: str
) -> CellResponse:
    scores, pcts, comps, _, _, _, _, version, role = _model_arrays(store, model)

    return CellResponse(
        cell_id=str(store.cell_ids[idx]),
        query_lat=round(lat, 4),
        query_lon=round(lon, 4),
        cell_lat=round(float(store.lat[idx]), 4),
        cell_lon=round(float(store.lon[idx]), 4),
        score=round(float(scores[idx]), 1),
        percentile=round(float(pcts[idx]), 1),
        components=ComponentScores(
            source=round(float(comps[idx, 0]), 2),
            energy=round(float(comps[idx, 1]), 2),
            pathway=round(float(comps[idx, 2]), 2),
            deposition=round(float(comps[idx, 3]), 2),
        ),
        confidence=str(store.confidence[idx]),
        model=model,
        model_version=version,
        model_role=role,  # type: ignore[arg-type]
    )


def get_cell(store: ArtifactStore, lat: float, lon: float, model: str) -> CellResponse:
    """Return prospectivity score and 4 component scores for a single cell (no GA values)."""
    _validate_model(model)
    idx = _lookup_valid_idx(store, lat, lon)
    return _build_cell_response(store, idx, lat, lon, model)


def get_explain(store: ArtifactStore, lat: float, lon: float, model: str) -> ExplainResponse:
    """Return full per-cell explanation: contributions, lifts, coverage, and GA comparison."""
    _validate_model(model)
    idx = _lookup_valid_idx(store, lat, lon)
    cell = _build_cell_response(store, idx, lat, lon, model)
    _, pcts, comps, families, contribs, lifts, _, _, _ = _model_arrays(store, model)

    fam_items = [
        FamilyContribution(
            family=families[j],
            label=store.family_label(families[j]),
            component=store.family_component(families[j]),
            contribution=round(float(contribs[idx, j]), 4),
            lift=round(float(lifts[idx, j]), 4),
        )
        for j in range(len(families))
    ]
    if model == "baseline":
        comp_logs = {
            COMPONENTS[k]: round(float(store.bl_ln_contribs[idx, k]), 4)
            for k in range(len(COMPONENTS))
        }
        contrib_block = ContributionsBlock(
            component_log_terms=comp_logs,
            floor_log_term=round(store.bl_floor_log_term, 4),
            families=fam_items,
        )
    else:
        contrib_block = ContributionsBlock(
            intercept=round(store.lr_intercept, 4), families=fam_items
        )

    top_contrib, top_drivers, limiting = _drivers_and_limits(
        store,
        families,
        lifts[idx],
        contribs[idx],
        model=model,
        fam_values_row=(store.bl_fam_values[idx] if model == "baseline" else None),
        comps_row=comps[idx],
    )

    flags = [store.has_geology[idx], store.has_geophysics[idx], store.has_crustal[idx]]
    present = [EVIDENCE_BASES[i] for i, ok in enumerate(flags) if ok]
    silent = [EVIDENCE_BASES[i] for i, ok in enumerate(flags) if not ok]
    conf = str(store.confidence[idx])
    cov_note = f"Supported by {len(present)}/3 evidence bases ({', '.join(present) or 'none'})."
    coverage = CoverageBlock(
        evidence_bases_present=present,
        evidence_bases_silent=silent,
        missing_layers=int(store.n_missing_families[idx]),
        confidence=conf,  # type: ignore[arg-type]
        notes=cov_note,
    )

    caveats = ["relative ranking, not a probability"]
    if model == "baseline" and len(top_drivers) < 3:
        caveats.append(
            f"Only {len(top_drivers)} active driver(s) with value > 0 at this cell (fewer than 3)."
        )
    if model == "logreg":
        caveats.append(
            "logreg (no_high_risk) is unstable under 50 km buffering and does not transfer "
            "across districts"
        )

    our_pct = float(pcts[idx])
    our_comp_pcts = store.lr_comps_pct[idx] if model == "logreg" else store.bl_comps_pct[idx]

    def _ga_item(
        ga_sc: np.ndarray, ga_pct: np.ndarray, ga_comp_pcts: np.ndarray
    ) -> GAComparisonItem:
        diffs = ga_comp_pcts[idx] - our_comp_pcts
        max_k = int(np.argmax(np.abs(diffs)))
        return GAComparisonItem(
            score=round(float(ga_sc[idx]), 3),
            percentile=round(float(ga_pct[idx]), 1),
            percentile_diff=round(our_pct - float(ga_pct[idx]), 1),
            largest_component_gap={
                "component": COMPONENTS[max_k],
                "ga_percentile": round(float(ga_comp_pcts[idx, max_k]), 1),
                "our_percentile": round(float(our_comp_pcts[max_k]), 1),
                "gap_points": round(float(diffs[max_k]), 1),
            },
        )

    comparison = {
        "ga_comprehensive": _ga_item(
            store.ga_comp_score, store.ga_comp_pct, store.ga_comp_comps_pct
        ),
        "ga_consistent": _ga_item(store.ga_cons_score, store.ga_cons_pct, store.ga_cons_comps_pct),
    }

    return ExplainResponse(
        **cell.model_dump(),
        contributions=contrib_block,
        top_contributor=top_contrib,
        top_drivers=top_drivers,
        limiting_factors=limiting,
        coverage=coverage,
        nearest_known_deposit=_nearest_deposit(store, idx),
        caveats=caveats,
        comparison=comparison,
    )


def _select_targets_from_mask(
    store: ArtifactStore,
    mask: np.ndarray,
    model: str,
    n: int,
    min_km_from_known: float,
    min_spacing_km: float,
    min_confidence: str,
) -> list[TargetItem]:
    scores, pcts, comps, families, contribs, lifts, _, _, _ = _model_arrays(store, model)

    cand_mask = mask & (store.cell_dist_to_deposit_km >= min_km_from_known)
    if min_confidence == "high":
        cand_mask &= store.confidence == "high"
    elif min_confidence == "medium":
        cand_mask &= (store.confidence == "high") | (store.confidence == "medium")

    cand_idx = np.where(cand_mask)[0]
    if len(cand_idx) == 0:
        return []

    order = cand_idx[np.argsort(scores[cand_idx])[::-1]]
    min_spacing_m = min_spacing_km * 1000.0
    selected: list[int] = []

    for idx in order:
        if min_spacing_m > 0 and selected:
            dx = store.x_m[selected] - store.x_m[idx]
            dy = store.y_m[selected] - store.y_m[idx]
            if np.any(dx * dx + dy * dy < min_spacing_m * min_spacing_m):
                continue
        selected.append(int(idx))
        if len(selected) >= n:
            break

    items: list[TargetItem] = []
    for rank, idx in enumerate(selected, start=1):
        _, top_d, _ = _drivers_and_limits(
            store,
            families,
            lifts[idx],
            contribs[idx],
            model=model,
            fam_values_row=(store.bl_fam_values[idx] if model == "baseline" else None),
            comps_row=comps[idx],
        )
        raw_reason = top_d[0].text if top_d else "No active drivers (all families have value 0)"
        # Strip trailing "(+0.255)" / "(below typical, -0.123)" so reason stays clean
        reason = (
            raw_reason.rsplit(" (", 1)[0]
            if raw_reason.endswith(")") and " (" in raw_reason
            else raw_reason
        )
        if len(top_d) >= 2:
            second_clean = (
                top_d[1].text.rsplit(" (", 1)[0]
                if top_d[1].text.endswith(")") and " (" in top_d[1].text
                else top_d[1].text
            )
            reason = f"{reason}; {second_clean}"
        flags = [store.has_geology[idx], store.has_geophysics[idx], store.has_crustal[idx]]
        present_bases = [EVIDENCE_BASES[i] for i, ok in enumerate(flags) if ok]
        lon_val = float(store.lon[idx])
        district = "Tennant Creek" if lon_val < 137.0 else "Cloncurry-Mount Isa"
        items.append(
            TargetItem(
                rank=rank,
                cell_id=str(store.cell_ids[idx]),
                district=district,
                lat=round(float(store.lat[idx]), 4),
                lon=round(lon_val, 4),
                score=round(float(scores[idx]), 1),
                percentile=round(float(pcts[idx]), 1),
                confidence=str(store.confidence[idx]),  # type: ignore[arg-type]
                reason=reason,
                components=ComponentScores(
                    source=round(float(comps[idx, 0]), 2),
                    energy=round(float(comps[idx, 1]), 2),
                    pathway=round(float(comps[idx, 2]), 2),
                    deposition=round(float(comps[idx, 3]), 2),
                ),
                evidence_bases_present=present_bases,
                nearest_known_deposit=_nearest_deposit(store, idx),
                top_drivers=top_d,
            )
        )
    return items


def get_targets(
    store: ArtifactStore,
    n: int,
    min_km_from_known: float,
    min_spacing_km: float,
    bbox: str | None,
    model: str,
    min_confidence: str,
) -> TargetsResponse:
    """Rank top prospective cells with distance-to-known and NMS spacing filters."""
    _validate_model(model)
    if min_confidence not in ("any", "medium", "high"):
        raise APIError(
            422,
            "invalid_parameter",
            f"Invalid min_confidence '{min_confidence}'.",
            hint="Use 'any', 'medium', or 'high'.",
        )

    mask = np.ones(store.n_valid, dtype=bool)
    if bbox:
        try:
            parts = [float(x) for x in bbox.split(",")]
            if len(parts) != 4:
                raise ValueError
            minlon, minlat, maxlon, maxlat = parts
        except ValueError as exc:
            raise APIError(
                422,
                "invalid_parameter",
                f"Invalid bbox '{bbox}'.",
                hint="Expected 'minlon,minlat,maxlon,maxlat'.",
            ) from exc
        if minlon >= maxlon or minlat >= maxlat:
            raise APIError(422, "invalid_parameter", "bbox min must be < max.")
        mask &= (
            (store.lon >= minlon)
            & (store.lon <= maxlon)
            & (store.lat >= minlat)
            & (store.lat <= maxlat)
        )

    targets = _select_targets_from_mask(
        store, mask, model, n, min_km_from_known, min_spacing_km, min_confidence
    )
    msg = (
        None
        if targets
        else "No valid cells matched the requested bbox, distance, and confidence filters."
    )
    districts_rep = sorted({t.district for t in targets})
    return TargetsResponse(
        params={
            "n": n,
            "min_km_from_known": min_km_from_known,
            "min_spacing_km": min_spacing_km,
            "bbox": bbox,
            "model": model,
            "min_confidence": min_confidence,
        },
        n_returned=len(targets),
        districts_represented=districts_rep,
        message=msg,
        targets=targets,
    )


def _region_mask(
    store: ArtifactStore, spec: RegionSpec, label: str
) -> tuple[np.ndarray, str, dict[str, Any]]:
    if spec.bbox is not None:
        minlon, minlat, maxlon, maxlat = spec.bbox
        if minlon >= maxlon or minlat >= maxlat:
            raise APIError(422, "invalid_parameter", f"{label}: bbox min must be < max.")
        mask = (
            (store.lon >= minlon)
            & (store.lon <= maxlon)
            & (store.lat >= minlat)
            & (store.lat <= maxlat)
        )
        name = spec.name or f"bbox({minlon:.2f},{minlat:.2f},{maxlon:.2f},{maxlat:.2f})"
        defn = {"type": "bbox", "bbox": [minlon, minlat, maxlon, maxlat]}
        return mask, name, defn

    if spec.lat is not None and spec.lon is not None and spec.radius_km is not None:
        validate_lonlat_in_bbox(spec.lat, spec.lon, store.meta["grid"]["bounds_wgs84"])
        cx, cy = lonlat_to_metric(spec.lon, spec.lat)
        r_m = spec.radius_km * 1000.0
        dx = store.x_m - cx
        dy = store.y_m - cy
        mask = (dx * dx + dy * dy) <= (r_m * r_m)
        name = spec.name or f"circle({spec.lat:.2f},{spec.lon:.2f},r={spec.radius_km:.0f}km)"
        defn = {"type": "circle", "lat": spec.lat, "lon": spec.lon, "radius_km": spec.radius_km}
        return mask, name, defn

    raise APIError(
        422,
        "invalid_parameter",
        f"{label} must specify either 'bbox' or ('lat', 'lon', 'radius_km').",
    )


def _summarize_region(
    store: ArtifactStore, mask: np.ndarray, name: str, model: str, definition: dict[str, Any]
) -> RegionSummary:
    if not np.any(mask):
        raise APIError(404, "no_data_at_location", f"Region '{name}' contains 0 valid cells.")

    scores, pcts, comps, _, _, _, top_fam, _, _ = _model_arrays(store, model)
    sc = scores[mask]
    pc = pcts[mask]
    cp = comps[mask]
    cf = store.confidence[mask]
    n_cells = int(mask.sum())

    cell_set = set(store.cell_ids[mask])
    n_dep = sum(1 for d in store.deposits if d["cell_id"] in cell_set)

    conf_counts = Counter(cf)
    conf_shares = {k: round(conf_counts.get(k, 0) / n_cells, 3) for k in ("high", "medium", "low")}

    top_fams = [
        f"{fam} ({store.family_label(fam)})" for fam, _ in Counter(top_fam[mask]).most_common(3)
    ]
    top_targets = _select_targets_from_mask(store, mask, model, 3, 0.0, 10.0, "any")

    return RegionSummary(
        name=name,
        definition=definition,
        n_cells=n_cells,
        area_km2=round(float(store.area_km2[mask].sum()), 1),
        score_mean=round(float(np.mean(sc)), 1),
        score_median=round(float(np.median(sc)), 1),
        score_p90=round(float(np.percentile(sc, 90)), 1),
        score_max=round(float(np.max(sc)), 1),
        share_in_top_10pct_of_study_area=round(float(np.mean(pc >= 90.0)), 3),
        mean_components=ComponentScores(
            source=round(float(np.mean(cp[:, 0])), 2),
            energy=round(float(np.mean(cp[:, 1])), 2),
            pathway=round(float(np.mean(cp[:, 2])), 2),
            deposition=round(float(np.mean(cp[:, 3])), 2),
        ),
        n_known_deposits=n_dep,
        confidence_shares=conf_shares,
        common_top_drivers=top_fams,
        top_targets=top_targets,
    )


def compare_regions(store: ArtifactStore, req: CompareRequest) -> CompareResponse:
    """Compare prospectivity statistics between two geographic regions."""
    _validate_model(req.model)
    mask_a, name_a, defn_a = _region_mask(store, req.region_a, "region_a")
    mask_b, name_b, defn_b = _region_mask(store, req.region_b, "region_b")

    sum_a = _summarize_region(store, mask_a, name_a, req.model, defn_a)
    sum_b = _summarize_region(store, mask_b, name_b, req.model, defn_b)

    diff = {
        "score_mean": round(sum_a.score_mean - sum_b.score_mean, 1),
        "score_median": round(sum_a.score_median - sum_b.score_median, 1),
        "score_p90": round(sum_a.score_p90 - sum_b.score_p90, 1),
        "share_in_top_10pct": round(
            sum_a.share_in_top_10pct_of_study_area - sum_b.share_in_top_10pct_of_study_area, 3
        ),
        "n_known_deposits": float(sum_a.n_known_deposits - sum_b.n_known_deposits),
    }
    return CompareResponse(model=req.model, region_a=sum_a, region_b=sum_b, difference=diff)


def deposits_geojson(store: ArtifactStore) -> dict[str, Any]:
    """Return known IOCG deposits as a GeoJSON FeatureCollection."""
    features = []
    for d in store.deposits:
        idx = int(d["cell_idx"])
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [round(d["lon"], 4), round(d["lat"], 4)],
                },
                "properties": {
                    "name": d["name"],
                    "type": d["type"],
                    "district": d["district"],
                    "cell_id": d["cell_id"],
                    "baseline_score": round(float(store.bl_score[idx]), 1),
                    "baseline_percentile": round(float(store.bl_pct[idx]), 1),
                    "confidence": str(store.confidence[idx]),
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}
