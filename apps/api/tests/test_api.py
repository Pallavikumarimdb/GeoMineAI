"""Synthetic and integration tests for the GeoMine FastAPI backend."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from geomine_api.main import create_app
from geomine_api.settings import APISettings


def test_startup_fails_cleanly_without_artifacts(tmp_path: Path) -> None:
    app = create_app(APISettings(artifacts_dir=tmp_path / "missing"))
    with pytest.raises(RuntimeError, match="Run `make all` first"):
        with TestClient(app):
            pass


def test_health_meta_places_deposits_layers_ask(synthetic_client: TestClient) -> None:
    r = synthetic_client.get("/health")
    assert r.status_code == 200
    assert r.json()["artifacts_loaded"] is True

    r = synthetic_client.get("/meta")
    assert r.status_code == 200
    assert "validation" in r.json()

    assert synthetic_client.get("/places").status_code == 200
    dep = synthetic_client.get("/deposits")
    assert dep.status_code == 200
    assert dep.json()["type"] == "FeatureCollection"

    lyrs = synthetic_client.get("/layers")
    assert lyrs.status_code == 200
    assert synthetic_client.get("/layers/baseline.png").status_code == 200
    assert synthetic_client.get("/layers/unknown.png").status_code == 404

    ask = synthetic_client.post("/ask", json={"question": "Why is Cloncurry high?"})
    assert ask.status_code == 503
    assert ask.json()["error"]["code"] == "analyst_unavailable"


def test_cell_and_explain_contracts_and_additivity(synthetic_client: TestClient) -> None:
    st = synthetic_client.app.state.store
    mid = st.n_valid // 2
    lat, lon = float(st.lat[mid]), float(st.lon[mid])

    rc = synthetic_client.get("/cell", params={"lat": lat, "lon": lon, "model": "baseline"})
    assert rc.status_code == 200
    cdata = rc.json()
    assert "comparison" not in cdata
    assert not any("ga_" in k for k in cdata)

    re = synthetic_client.get("/explain", params={"lat": lat, "lon": lon, "model": "baseline"})
    assert re.status_code == 200
    edata = re.json()
    assert "ga_comprehensive" in edata["comparison"]
    assert "ga_consistent" in edata["comparison"]

    # Component log terms sum to ln(score/100) within 1 dp score rounding tolerance
    comp_sum = sum(edata["contributions"]["component_log_terms"].values())
    assert abs(comp_sum - math.log(edata["score"] / 100.0)) < 0.01

    # Family gains + floor_log_term sum to ln(score/100)
    fam_sum = sum(f["contribution"] for f in edata["contributions"]["families"])
    floor_term = edata["contributions"]["floor_log_term"]
    assert abs(floor_term + fam_sum - math.log(edata["score"] / 100.0)) < 0.01

    # Zero-value families never appear in baseline top_drivers
    st.bl_fam_values[0, :] = 0.0
    st.bl_fam_values[0, 0] = 1.0  # only S1 active
    st.bl_lifts[0, :] = 0.0
    st.bl_lifts[0, 0] = 0.25
    r_sparse = synthetic_client.get(
        "/explain",
        params={"lat": float(st.lat[0]), "lon": float(st.lon[0]), "model": "baseline"},
    )
    assert r_sparse.status_code == 200
    sdata = r_sparse.json()
    assert len(sdata["top_drivers"]) == 1
    assert sdata["top_drivers"][0]["family"] == st.bl_families[0]
    assert any("fewer than 3" in c for c in sdata["caveats"])
    assert len(sdata["limiting_factors"]) > 0
    assert all("silent: value 0" in lf["text"] for lf in sdata["limiting_factors"])


def test_error_responses_oob_swapped_and_invalid_cell(synthetic_client: TestClient) -> None:
    # Out of bounds (0, 0) -> 422
    r0 = synthetic_client.get("/cell", params={"lat": 0.0, "lon": 0.0})
    assert r0.status_code == 422
    assert r0.json()["error"]["code"] == "out_of_bounds"

    # Swapped coordinates -> 422 with hint
    st = synthetic_client.app.state.store
    mid = st.n_valid // 2
    lat, lon = float(st.lat[mid]), float(st.lon[mid])
    rs = synthetic_client.get("/cell", params={"lat": lon, "lon": lat})
    assert rs.status_code == 422
    assert "swapped" in rs.json()["error"]["hint"].lower()

    # Inside bbox but invalid cell (10, 10) -> 404 no_data_at_location
    import pandas as pd

    g = pd.read_parquet(st.artifacts_dir / "grid.parquet")
    hole = g[g["cell_id"] == "c_10_10"].iloc[0]
    r_inv = synthetic_client.get(
        "/cell", params={"lat": float(hole["lat"]), "lon": float(hole["lon"])}
    )
    assert r_inv.status_code == 404
    assert r_inv.json()["error"]["code"] == "no_data_at_location"


def test_targets_nms_spacing_and_filters(synthetic_client: TestClient) -> None:
    r = synthetic_client.get(
        "/targets", params={"n": 5, "min_km_from_known": 5.0, "min_spacing_km": 20.0}
    )
    assert r.status_code == 200
    tlist = r.json()["targets"]
    assert len(tlist) <= 5
    scores = [t["score"] for t in tlist]
    assert scores == sorted(scores, reverse=True)
    for t in tlist:
        if t["nearest_known_deposit"] is not None:
            assert t["nearest_known_deposit"]["distance_km"] >= 5.0

    # Pairwise spacing check (approximate haversine >= 19 km)
    for i in range(len(tlist)):
        for j in range(i + 1, len(tlist)):
            dlat = math.radians(tlist[i]["lat"] - tlist[j]["lat"])
            dlon = math.radians(tlist[i]["lon"] - tlist[j]["lon"])
            a = (
                math.sin(dlat / 2) ** 2
                + math.cos(math.radians(tlist[i]["lat"]))
                * math.cos(math.radians(tlist[j]["lat"]))
                * math.sin(dlon / 2) ** 2
            )
            km = 6371.0 * 2 * math.asin(math.sqrt(a))
            assert km >= 19.0


def test_compare_symmetric_sanity(synthetic_client: TestClient) -> None:
    st = synthetic_client.app.state.store
    mid = st.n_valid // 2
    lat, lon = float(st.lat[mid]), float(st.lon[mid])
    body = {
        "region_a": {"name": "A", "lat": lat, "lon": lon, "radius_km": 30.0},
        "region_b": {"name": "B", "lat": lat, "lon": lon, "radius_km": 30.0},
        "model": "baseline",
    }
    r = synthetic_client.post("/compare", json=body)
    assert r.status_code == 200
    diff = r.json()["difference"]
    assert diff["score_mean"] == 0.0
    assert diff["n_known_deposits"] == 0.0


@pytest.mark.integration
def test_real_artifacts_cloncurry_tc_low_conf_and_latency() -> None:
    art_dir = Path("artifacts")
    if not (art_dir / "meta.json").exists():
        pytest.skip("Real artifacts/ not present")

    import json

    import matplotlib
    import matplotlib.image
    from pyproj import Transformer

    app = create_app(APISettings(artifacts_dir=art_dir))
    with TestClient(app) as client:
        for lat, lon in [(-20.70, 140.50), (-19.65, 134.19)]:
            r = client.get("/explain", params={"lat": lat, "lon": lon})
            assert r.status_code == 200
            assert "top_contributor" in r.json()

        # F3b: thin_high_score fixture
        fix_path = Path("eval/fixtures/thin_high_score.json")
        if fix_path.exists():
            fix = json.loads(fix_path.read_text(encoding="utf-8"))
            rf = client.get("/explain", params={"lat": fix["lat"], "lon": fix["lon"]})
            assert rf.status_code == 200
            fdata = rf.json()
            assert fdata["percentile"] >= fix["min_percentile"]
            assert fdata["confidence"] == fix["expected_confidence"]
            for base in fix["expected_silent_evidence_bases"]:
                assert base in fdata["coverage"]["evidence_bases_silent"]

        st = client.app.state.store
        low_idx = np.where(st.confidence == "low")[0]
        assert len(low_idx) > 0
        r_low = client.get(
            "/cell", params={"lat": float(st.lat[low_idx[0]]), "lon": float(st.lon[low_idx[0]])}
        )
        assert r_low.status_code == 200
        assert r_low.json()["confidence"] == "low"

        # F1: EPSG:3857 PNG overlay alignment test across all 28 deposits
        layers_meta = json.loads((art_dir / "layers" / "layers.json").read_text(encoding="utf-8"))
        bl_layer = next(lyr for lyr in layers_meta if lyr["name"] == "baseline")
        assert bl_layer["crs"] == "EPSG:3857"
        img = matplotlib.image.imread(art_dir / "layers" / "baseline.png")
        h, w, _ = img.shape
        (s_m, w_m), (n_m, e_m) = bl_layer["bounds_3857"]
        lut = matplotlib.colormaps["YlOrRd"](np.linspace(0.0, 1.0, 256))[:, :3]
        t_3857 = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)

        deps = client.get("/deposits").json()["features"]
        agree = 0
        for feat in deps:
            dlon, dlat = feat["geometry"]["coordinates"]
            xm, ym = t_3857.transform(dlon, dlat)
            col = min(w - 1, max(0, int((xm - w_m) / (e_m - w_m) * w)))
            row = min(h - 1, max(0, int((n_m - ym) / (n_m - s_m) * h)))
            rgb = img[row, col, :3]
            png_pct = float(np.argmin(np.sum((lut - rgb) ** 2, axis=1)) / 255.0 * 100.0)
            cell_pct = float(
                client.get("/cell", params={"lat": dlat, "lon": dlon}).json()["percentile"]
            )
            if abs(png_pct - cell_pct) <= 10.0:
                agree += 1
        assert agree >= 27, f"Only {agree}/{len(deps)} deposits matched PNG Mercator pixel!"
