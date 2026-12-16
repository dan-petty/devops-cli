## MODIFIED Requirements

### Requirement: Every hosted gateway group has a price
The pricing registry SHALL price every group of `CONST_AI_GATEWAY_HOSTED_MODELS` with no setting and no price file. For a group that genai-prices does not price, the registry SHALL take the built-in price of the group, under its route name and its deployment model.

#### Scenario: Each hosted group by both names
- **WHEN** a reply of each hosted group names the route name, or the deployment model such as `openrouter/deepseek/deepseek-v4.1-flash-1214`, and no backend, and no setting and no file price the model
- **THEN** no call has the pricing source `unknown`

#### Scenario: An agent run on the DeepSeek group
- **WHEN** an agent run on `deepseek-v4.1-flash-1214` gets a reply that names `deepseek-v4.1-flash-1214` and uses 1,000,000 prompt tokens, 900,000 of them cached, and 100,000 completion tokens
- **THEN** the record has the pricing source `builtin:hosted_group_prices` and a cost of 0.0663 USD, and `devops_cli_ai_spend_usd_total` adds 0.0663 with the `model` label `deepseek-v4.1-flash-1214`

### Requirement: Agent run is priced at the deployment that answered
Both `spend_capability` and `record_run_spend` SHALL price a gateway agent call at the deployment model captured from `x-litellm-model-name`.

#### Scenario: An agent run answered by the order-2 deployment
- **WHEN** a test runs an agent or `record_run_spend` on a gateway stub answering with `x-litellm-model-name` set to `openrouter/deepseek/deepseek-v4.1-flash` and 1,000,000 input tokens
- **THEN** the ledger row records `openrouter/deepseek/deepseek-v4.1-flash` and 0.3 USD rather than 0.1 USD

### Requirement: Chat call keeps the deployment price
`LLMClient` SHALL keep pricing a chat gateway call at the deployment model named in `x-litellm-model-name`.

#### Scenario: A chat call answered by the order-1 deployment
- **WHEN** a chat call through a gateway stub receives `x-litellm-model-name` set to `openrouter/deepseek/deepseek-v4.1-flash-1214` and 1,000,000 input tokens
- **THEN** the ledger row records that deployment model and 0.1 USD

### Requirement: A reply with no deployment header falls back to the group
When a gateway reply omits `x-litellm-model-name`, the client spend ledger MUST fall back to the reply body's model group and its group price.

#### Scenario: An agent reply with no deployment header
- **WHEN** an agent runs on a gateway stub whose reply omits `x-litellm-model-name` and sets body model `deepseek-v4.1-flash-1214` with 1,000,000 input tokens
- **THEN** the ledger row records `served_model` as `deepseek-v4.1-flash-1214` and 0.1 USD

### Requirement: A price records whether its rates are an upper bound
`ModelPricing` SHALL hold `upper_bound`, a boolean that is `False` for a price that names no bound. A price whose rates are set as a ceiling for the endpoints that serve its route SHALL record an upper bound. The built-in price of the gateway group `deepseek-v4.1-flash` SHALL record an upper bound under its route name and under its deployment model `openrouter/deepseek/deepseek-v4.1-flash`.

#### Scenario: The bound of the group price and of a price that a person sets
- **WHEN** a test reads the price that `PricingRegistry.get_pricing` returns for `deepseek-v4.1-flash`, for `deepseek/deepseek-v4.1-flash` and for `openrouter/deepseek/deepseek-v4.1-flash`, and it reads the price of `deepseek/deepseek-v4.1-flash` from a registry whose `ai.price_overrides` sets the same rates for `deepseek-v4.1-flash`
- **THEN** the three group prices record an upper bound, and the price of `ai.price_overrides` records an exact rate

#### Scenario: A price of a named endpoint keeps an exact rate
- **WHEN** a test reads the price that `PricingRegistry.get_pricing` returns for `openrouter/deepseek/deepseek-v4.1-flash-1214:floor`
- **THEN** the price records an exact rate of 0.0784, 0.2352 and 0.002352 USD per million prompt, completion and cache-read tokens, because its comment records the rates of the endpoint `deepinfra/fp8/flex` that the gateway used until 2026-11-16

## ADDED Requirements

### Requirement: The price of the dated DeepSeek group is the bound of the gateway
The built-in price of the gateway group `deepseek-v4.1-flash-1214` SHALL record an upper bound under its route name and under its deployment model `openrouter/deepseek/deepseek-v4.1-flash-1214`. Its prompt and completion rates SHALL be the `provider.max_price` that the order-1 deployment of the gateway sets. Its cache-read rate SHALL be the highest cache-read rate of the endpoints inside that bound.

#### Scenario: The dated group price is the bound
- **WHEN** a test reads the price that `PricingRegistry.get_pricing` returns for `deepseek-v4.1-flash-1214` and for `openrouter/deepseek/deepseek-v4.1-flash-1214`
- **THEN** each price records an upper bound, with 0.1 USD for prompt tokens, 0.5 USD for completion tokens and 0.007 USD for cache-read tokens, per million tokens

#### Scenario: A list rate keeps an exact rate
- **WHEN** a test reads the price that `PricingRegistry.get_pricing` returns for `qwen3.8-flash`
- **THEN** the price records an exact rate, because its rates name no ceiling
