## ADDED Requirements

### Requirement: A price records whether its rates are an upper bound
`ModelPricing` SHALL hold `upper_bound`, a boolean that is `False` for a price that names no bound. A price whose rates are set as a ceiling for the endpoints that serve its route SHALL record an upper bound. The built-in price of the gateway group `deepseek-v4.1-flash` SHALL record an upper bound under its route name and under its deployment model `openrouter/deepseek/deepseek-v4.1-flash`.

#### Scenario: The bound of the group price and of a price that a person sets
- **WHEN** a test reads the price that `PricingRegistry.get_pricing` returns for `deepseek-v4.1-flash`, for `deepseek/deepseek-v4.1-flash` and for `openrouter/deepseek/deepseek-v4.1-flash`, and it reads the price of `deepseek/deepseek-v4.1-flash` from a registry whose `ai.price_overrides` sets the same rates for `deepseek-v4.1-flash`
- **THEN** the three group prices record an upper bound, and the price of `ai.price_overrides` records an exact rate

#### Scenario: A price of a named endpoint keeps an exact rate
- **WHEN** a test reads the price that `PricingRegistry.get_pricing` returns for `deepseek-v4.1-flash-1017`
- **THEN** the price records an exact rate, because its comment records the rates of the endpoint that the gateway used
