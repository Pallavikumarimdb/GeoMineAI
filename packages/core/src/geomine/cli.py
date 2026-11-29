"""Typer CLI entrypoint for GeoMine."""

from __future__ import annotations

import typer

app = typer.Typer(
    name="geomine",
    help="GeoMine: reproducible IOCG mineral prospectivity pipeline.",
    no_args_is_help=True,
)


@app.command()
def download(
    force: bool = typer.Option(False, "--force", help="Re-download even if cached."),
) -> None:
    """Download Geoscience Australia data packages into data/raw/."""
    from geomine.io.download import run_download

    run_download(force=force)


@app.command()
def inventory(
    force: bool = typer.Option(False, "--force", help="Re-run inventory even if cached."),
) -> None:
    """Inspect all GDB layers and Excel sheets; write docs/inventory.md and config/layers.yaml."""
    from geomine.inventory import run_inventory

    run_inventory(force=force)


@app.command()
def grid(
    force: bool = typer.Option(False, "--force", help="Rebuild grid even if cached."),
    profile: str | None = typer.Option(None, "--profile", help="Grid profile: dev or final."),
) -> None:
    """Build regular EPSG:3577 grid and spatial CV blocks."""
    from geomine.grid import run_grid

    run_grid(force=force, profile=profile)


@app.command()
def labels(
    force: bool = typer.Option(False, "--force", help="Rebuild labels even if cached."),
    profile: str | None = typer.Option(None, "--profile", help="Grid profile: dev or final."),
) -> None:
    """Filter IOCG deposits and snap to grid cells."""
    from geomine.labels import run_labels

    run_labels(force=force, profile=profile)


@app.command()
def features(
    force: bool = typer.Option(False, "--force", help="Rebuild features even if cached."),
    profile: str | None = typer.Option(None, "--profile", help="Grid profile: dev or final."),
) -> None:
    """Extract mineral-system features and coverage flags onto the grid."""
    from geomine.features.extract import run_features

    run_features(force=force, profile=profile)


@app.command()
def baseline(
    force: bool = typer.Option(False, "--force", help="Re-score baseline even if cached."),
    profile: str | None = typer.Option(None, "--profile", help="Grid profile: dev or final."),
) -> None:
    """Run transparent weighted-geometric-mean baseline model."""
    from geomine.models.baseline import run_baseline

    run_baseline(force=force, profile=profile)


@app.command()
def train(
    force: bool = typer.Option(False, "--force", help="Retrain model even if cached."),
    profile: str | None = typer.Option(None, "--profile", help="Grid profile: dev or final."),
) -> None:
    """Train logistic regression ablations with spatial block CV."""
    from geomine.models.logreg import run_train

    run_train(force=force, profile=profile)


@app.command()
def evaluate(
    profile: str | None = typer.Option(None, "--profile", help="Grid profile: dev or final."),
) -> None:
    """Compare all models (baseline, LR ablations, GA maps) on full valid set."""
    from geomine.validation.ga_compare import run_ga_compare

    run_ga_compare(profile=profile)


@app.command()
def explain(
    profile: str | None = typer.Option(None, "--profile", help="Grid profile: dev or final."),
) -> None:
    """Write LR coefficients and meta.json into artifacts_dir."""
    from geomine.models.explain import run_explain

    run_explain(profile=profile)


@app.command()
def layers(
    profile: str | None = typer.Option(None, "--profile", help="Grid profile: dev or final."),
) -> None:
    """Render EPSG:4326 PNG overlays, layers.json, and footprint.geojson."""
    from geomine.layers_render import run_layers

    run_layers(profile=profile)


@app.command("all")
def run_all(
    force: bool = typer.Option(False, "--force", help="Force recompute all steps."),
    profile: str | None = typer.Option(None, "--profile", help="Grid profile: dev or final."),
) -> None:
    """Run the full end-to-end GeoMine pipeline."""
    import time

    steps: list[tuple[str, object]] = [
        ("download", lambda: download(force=force)),
        ("inventory", lambda: inventory(force=force)),
        ("grid", lambda: grid(force=force, profile=profile)),
        ("labels", lambda: labels(force=force, profile=profile)),
        ("features", lambda: features(force=force, profile=profile)),
        ("baseline", lambda: baseline(force=force, profile=profile)),
        ("train", lambda: train(force=force, profile=profile)),
        ("explain", lambda: explain(profile=profile)),
        ("evaluate", lambda: evaluate(profile=profile)),
        ("layers", lambda: layers(profile=profile)),
    ]
    timings: list[tuple[str, float]] = []
    t_total = time.perf_counter()
    for name, fn in steps:
        t0 = time.perf_counter()
        fn()  # type: ignore[operator]
        dt = time.perf_counter() - t0
        timings.append((name, dt))
        typer.echo(f"[timing] {name}: {dt:.2f}s")

    total_dt = time.perf_counter() - t_total
    typer.echo("[timing] Summary:")
    for name, dt in timings:
        typer.echo(f"  {name:<12} {dt:>8.2f}s")
    typer.echo(f"  {'total':<12} {total_dt:>8.2f}s")


if __name__ == "__main__":
    app()
