.PHONY: setup download inventory grid labels features baseline train evaluate pipeline test lint all

setup:
	uv sync --all-packages

download:
	uv run geomine download

inventory:
	uv run geomine inventory

grid:
	uv run geomine grid

labels:
	uv run geomine labels

features:
	uv run geomine features

baseline:
	uv run geomine baseline

train:
	uv run geomine train

evaluate:
	uv run geomine evaluate

pipeline: grid labels features baseline

test:
	uv run pytest

lint:
	uv run ruff check packages/
	uv run ruff format --check packages/

all:
	uv run geomine all
