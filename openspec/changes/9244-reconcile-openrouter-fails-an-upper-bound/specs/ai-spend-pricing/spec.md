## ADDED Requirements

### Requirement: A price records whether its rates are an upper bound
`ModelPricing` SHALL hold `upper_bound`, a boolean that is `False` for a price that names no bound. A price whose rates are the top of what its providers charge SHALL record an upper bound. The built-in price of the gateway group `deepseek-v4.1-flash` SHALL record an upper bound under its route name and under its deployment model `openrouter/deepseek/deepseek-v4.1-flash`.

#### Scenario: The bound of the group price and the default
- **WHEN** a test reads the price that `PricingRegistry.get_pricing` returns for `deepseek-v4.1-flash`, for `deepseek/deepseek-v4.1-flash` and for `openrouter/deepseek/deepseek-v4.1-flash`, and it builds a `ModelPricing` that names no bound
- **THEN** the three group prices record an upper bound, and the price that names no bound records an exact rate

#### Scenario: A price of a named endpoint keeps an exact rate
- **WHEN** a test reads the price that `PricingRegistry.get_pricing` returns for `deepseek-v4.1-flash-1017`
- **THEN** the price records an exact rate, because its comment records the rates of the endpoint that the gateway used
