# Proposal: Adapt to ty 1.3.0 and genai-prices 0.3.0

## Why

Issue #9233. Renovate #9171 updates ty from 1.1.0 to 1.3.0 and genai-prices from 0.2.5 to 0.3.0. Two checks fail on it.

- ty 1.3.0 types the result of `datetime.fromisoformat` as `datetime[tzinfo] | datetime[None]`, so it reports `unsupported-operator` for a subtraction at 4 sites. A subtraction of a naive and an aware datetime raises `TypeError` at run time, so the new report is correct.
- genai-prices 0.3.0 moves the price URL of `genai_prices.UpdatePrices().url` to another host. The fetch code reads the URL from the library, but the dry-run plan of `ai cost update-pricing` and one test hold a copy of the old URL.

## What Changes

- A new helper `parse_iso_utc` in `devops_cli.core.timestamps` returns an aware UTC datetime, and counts a text with no offset as UTC. The 4 sites use it: `_run_seconds` (`ai/review/pipeline.py`), `_calculate_days_active` (`ai/spend/payoff.py`), `format_timestamp_age` (`output/formatters/scalars.py`) and `_compute_uptime` (`sandbox/engine.py`).
- `plan_ai_cost_update_pricing` reads its default URL from `genai_prices.UpdatePrices().url`, as the fetch does.
- The test of the remote price update compares the request host with the host of that URL, and a new test checks the plan against that URL.
- No custom URL and no ignore comment or rule is added.

## Capabilities

- Modified: `ai-spend-pricing`.

## Impact

`ai cost update-pricing --dry-run` names the URL that the installed genai-prices fetches. The 4 sites give the same result for aware texts, and a mixed naive and aware pair no longer raises `TypeError`. Each change works with ty 1.1.0 and 1.3.0 and with genai-prices 0.2.5 and 0.3.0, so this change can merge before #9171. It unblocks #9171.

## Feasibility

On the head of #9171, `ty check` gave 4 `unsupported-operator` findings at the 4 sites, and shard 5 of the tests failed on `test_pricing_registry_remote_catalog_update` for the host. With this change, `uv run ty check` prints `All checks passed!`, and `uv run pytest tests/core/test_timestamps.py tests/ai/spend/test_ai_spend_pricing.py -q` gives 79 passed.

## Existing Tool Considered

- `genai_prices.UpdatePrices().url` gives the price URL, so no URL is copied.
- The standard library `datetime.fromisoformat` parses the text, and `datetime.astimezone` and `datetime.replace(tzinfo=UTC)` set the zone. No parser package is needed.
- A `# ty: ignore` comment was rejected: the finding is a real `TypeError` risk.
