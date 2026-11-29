.PHONY: setup download inventory grid labels features baseline train evaluate explain layers pipeline test lint all all-dev api api-test openapi bench web-dev web-build web-test web-lint e2e eval eval-mock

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

layers:
	uv run geomine layers

pipeline: grid labels features baseline

test:
	uv run pytest -m "not integration"

lint:
	uv run ruff check packages/ apps/
	uv run ruff format --check packages/ apps/

all:
	uv run geomine all --profile final

all-dev:
	uv run geomine all --profile dev

api:
	uv run uvicorn geomine_api.main:app --host 0.0.0.0 --port 8000 --reload

api-test:
	uv run pytest apps/api/tests

openapi:
	uv run python -c "import json; from pathlib import Path; from geomine_api.main import app; Path('docs/openapi.json').write_text(json.dumps(app.openapi(), indent=2), encoding='utf-8')"

bench:
	uv run python scripts/bench_api.py

web-dev:
	cd apps/web && npm run dev

web-build:
	cd apps/web && npm run build

web-test:
	cd apps/web && npm test

web-lint:
	cd apps/web && npm run lint && npm run typecheck

e2e:
	@docker compose ps --status running -q app | grep -q . || docker compose up -d --build
	cd apps/web && npm run test:e2e

eval:
	uv run python eval/run_eval.py --suite eval/questions.yaml --provider live --repeats 3

eval-mock:
	uv run python eval/run_eval.py --suite eval/questions.yaml --provider mock --repeats 1
