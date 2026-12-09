## ADDED Requirements

### Requirement: The pricing update plan names the URL that genai-prices fetches

The dry-run plan of `devops ai cost update-pricing` with no source SHALL name the URL of `genai_prices.UpdatePrices().url` as its one GET request, so the plan and the fetch use the same URL after a library update.

#### Scenario: A dry run with no source

- **WHEN** `plan_ai_cost_update_pricing` runs with no source
- **THEN** the plan holds one request with the method `GET` and the target `genai_prices.UpdatePrices().url`
