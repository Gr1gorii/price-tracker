# Shortcuts for the common tasks. Every target is a plain uv command; see README.md.
.PHONY: setup test check report analysis models survival train serve monitor bench dbt dbt-docs all

setup:
	uv sync --group ml --group analysis

test:
	uv run --group ml pytest -q

check:
	uv run bfp check --from 2026-11-20 --to 2026-12-01
	uv run bfp hypotheses

report:
	uv run python scripts/report.py

analysis:
	uv run python scripts/da_analysis.py

models:
	uv run --group analysis python scripts/ds_models.py

train:
	uv run --group ml python -m bfp.ml.train

serve:
	uv run --group ml uvicorn bfp.ml.serve:app --port 8000

monitor:
	uv run --group ml python -m bfp.ml.monitor exports/label_episodes.csv

bench:
	uv run --group ml python -m bfp.ml.bench

all: check report analysis models train test

survival: dbt
	uv run --group analysis python scripts/survival.py

dbt:
	uv run --group dbt dbt build --project-dir dbt --profiles-dir dbt

dbt-docs:
	uv run --group dbt dbt docs generate --project-dir dbt --profiles-dir dbt --static
	@echo "open dbt/target/static_index.html"
