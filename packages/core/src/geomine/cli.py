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
) -> None:
    """Extract mineral-system features and coverage flags onto the grid."""
    typer.echo("Phase 3: `geomine features` not yet implemented.")
    raise typer.Exit(code=1)


@app.command()
def baseline(
    force: bool = typer.Option(False, "--force", help="Re-score baseline even if cached."),
) -> None:
    """Run transparent weighted-geometric-mean baseline model."""
    typer.echo("Phase 4: `geomine baseline` not yet implemented.")
    raise typer.Exit(code=1)


@app.command()
def train(
    force: bool = typer.Option(False, "--force", help="Retrain model even if cached."),
) -> None:
    """Train logistic regression model with spatial block CV."""
    typer.echo("Phase 5: `geomine train` not yet implemented.")
    raise typer.Exit(code=1)


@app.command()
def evaluate(
    force: bool = typer.Option(False, "--force", help="Re-evaluate even if cached."),
) -> None:
    """Evaluate baseline, logistic regression, and GA map on held-out spatial folds."""
    typer.echo("Phase 5: `geomine evaluate` not yet implemented.")
    raise typer.Exit(code=1)


@app.command("all")
def run_all(
    force: bool = typer.Option(False, "--force", help="Force recompute all steps."),
) -> None:
    """Run the full end-to-end GeoMine pipeline."""
    download(force=force)
    inventory(force=force)
    grid(force=force)
    labels(force=force)
    features(force=force)
    baseline(force=force)
    train(force=force)
    evaluate(force=force)


if __name__ == "__main__":
    app()
