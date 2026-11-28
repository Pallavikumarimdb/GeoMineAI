.PHONY: setup download inventory grid labels features baseline train evaluate explain pipeline test lint all all-dev

setup:
	uv sync --all-packages --all-extras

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

explain:
	uv run geomine explain

pipeline: grid labels features baseline

test:
	uv run pytest

lint:
	uv run ruff check packages/
	uv run ruff format --check packages/

all:
	uv run geomine all --profile final

all-dev:
	uv run geomine all --profile dev
