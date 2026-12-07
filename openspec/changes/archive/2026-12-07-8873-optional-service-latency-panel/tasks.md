# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests in `tests/grafana/test_service_dashboard.py` for `latency_panel=False`, unchanged default output, and dashboard lint
  - Verification: `$ uv run pytest -q tests/grafana/test_service_dashboard.py -k latency_panel`
- [x] 1.2 Add `latency_panel: bool = True` to `ServiceSpec` and gate the Latency panel and queries in `_golden_signals`
  - Verification: `$ uv run pytest -q tests/grafana`

## 2. Documents

- [x] 2.1 Document `latency_panel`, validate OpenSpec, and run `make lint` and `devops test fail-to-pass`
  - Verification: `$ npm exec --offline -- openspec validate --all --strict && make lint`
