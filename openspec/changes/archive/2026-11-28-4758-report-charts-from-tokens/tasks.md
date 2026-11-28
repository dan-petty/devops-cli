# Tasks

## 1. Dependencies and TDD Tests
- [x] 1.1 Add optional extra `report` (`altair==6.3.0`, `vl-convert-python==1.9.0.post1`) in `pyproject.toml`, update `uv.lock`, and write `tests/design/test_charts.py`
  - Verification: `$ uv sync --locked --all-groups --all-extras && uv run pytest tests/design/test_charts.py`

## 2. Chart Config and C12 Builders
- [x] 2.1 Implement `src/devops_cli/design/charts.py` (`vega_config`, `register_themes`, `render_svg_pair`, burn-rate, error-budget, golden-signal, and toil builders)
  - Verification: `$ uv run pytest tests/design -q && uv run devops ci --check --no-cache --only lint,format,typecheck,deps,lockfile,constructs`
