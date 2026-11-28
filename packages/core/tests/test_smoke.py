"""Smoke tests for Phase 0 scaffold."""

from __future__ import annotations

from geomine.cli import app
from geomine.config import load_config
from typer.testing import CliRunner


def test_config_loads() -> None:
    cfg = load_config()
    assert cfg.grid.crs_metric == "EPSG:3577"
    assert cfg.grid.block_size_m >= 50000
    assert abs(sum(cfg.baseline_weights.weights.values()) - 1.0) < 1e-6


def test_cli_help() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for cmd in [
        "download",
        "inventory",
        "grid",
        "labels",
        "features",
        "baseline",
        "train",
        "evaluate",
        "all",
    ]:
        assert cmd in result.output


def test_import_contracts_does_not_import_geo_deps() -> None:
    import subprocess
    import sys

    code = (
        "import sys, geomine.contracts; "
        "bad = [m for m in ('geopandas', 'rasterio', 'pyogrio', 'sklearn') if m in sys.modules]; "
        "assert not bad, f'Unexpected imports: {bad}'"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
