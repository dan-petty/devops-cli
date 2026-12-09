# Tasks

## 1. Parse a timestamp as UTC

Kind: behavior. Reads: `src/devops_cli/ai/review/pipeline.py`, `src/devops_cli/ai/spend/payoff.py`, `src/devops_cli/output/formatters/scalars.py`, `src/devops_cli/sandbox/engine.py`. Changes: `tests/core/test_timestamps.py`, `src/devops_cli/core/timestamps.py`.

- [x] 1.1 Tests for the aware UTC result of each form, the mixed naive and aware subtraction, the offset conversion and the `ValueError` fail first.
  - Verification: `$ uv run pytest tests/core/test_timestamps.py -q`
- [x] 1.2 `parse_iso_utc` exists and the 4 sites use it.
  - Verification: `$ uv run ty check`

## 2. Read the price URL from genai-prices

Kind: behavior. Changes: `tests/ai/spend/test_ai_spend_pricing.py`, `src/devops_cli/ai/ai_plans.py`.

- [x] 2.1 A test for the URL of the dry-run plan fails first, and the remote update test compares the host of `genai_prices.UpdatePrices().url`.
  - Verification: `$ uv run pytest tests/ai/spend/test_ai_spend_pricing.py -q`
- [x] 2.2 `plan_ai_cost_update_pricing` reads `genai_prices.UpdatePrices().url`.
  - Verification: `$ uv run pytest tests/ai/spend/test_ai_spend_pricing.py -q`

## Results

- `uv run ty check` prints `All checks passed!`.
- `uv run pytest tests/core/test_timestamps.py tests/ai/spend/test_ai_spend_pricing.py -q` gives 79 passed.
