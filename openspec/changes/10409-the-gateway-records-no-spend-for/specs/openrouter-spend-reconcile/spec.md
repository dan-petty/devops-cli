## ADDED Requirements

### Requirement: The decision model without a gateway record passes the gateway check
`devops ai spend reconcile-openrouter` SHALL NOT apply the gateway band check to the model that `ai.decision_model` names when the gateway spend of that model is zero. The billed-versus-configured band of that model SHALL stay. This is the one exception to the gateway band check of "Daily reconciliation fails over 5 percent" and of "The gateway check is one-sided for an upper-bound price".

#### Scenario: The day of 2026-12-16 passes
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` runs `devops ai spend reconcile-openrouter --day 2026-12-16 --format json` with `DEVOPS_CLI_AI_DECISION_MODEL` set to `typesafe/jev-1.14`, an Activity row of `typesafe/jev-1.14` with 395,030 prompt tokens and 10,344 completion tokens billed `0.0165` USD, and a gateway series of `typesafe/jev-1.14` with the value `0`
- **THEN** the command exits 0, `within_tolerance` is true, the JSON row of `typesafe/jev-1.14` holds `usage_usd` `0.0165`, `configured_usd` `0.01659126`, `gateway_usd` `0` and `gateway_within_band` true, and a text run of the same day exits 0 with no `[GATEWAY OUT OF BAND]` on the row of `typesafe/jev-1.14`

#### Scenario: The gateway holds no series for the decision model
- **WHEN** the same test gives the Prometheus answer no series for `typesafe/jev-1.14`
- **THEN** the command exits 0 and the JSON row of `typesafe/jev-1.14` holds `gateway_usd` `0` and `gateway_within_band` true

#### Scenario: The billed cost of the decision model disagrees with its configured price
- **WHEN** the same test bills the 395,030 prompt tokens of `typesafe/jev-1.14` at `0.20` USD, which is outside the band of the configured `0.0166` USD, with a gateway spend of zero
- **THEN** the command exits 1, `models_within_band` is false, and the text report marks the row of `typesafe/jev-1.14` with `[OUT OF BAND]`

#### Scenario: The configured decision model name is not Jev
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` sets `DEVOPS_CLI_AI_DECISION_MODEL` to `typesafe/jev-1.15` and runs the day twice, first with an Activity row of `typesafe/jev-1.15` billed `0.0165` USD and no gateway spend, then with the 395,030-token row of `typesafe/jev-1.14` billed `0.0165` USD and no gateway spend
- **THEN** the first run exits 0 with the row of `typesafe/jev-1.15` holding `gateway_within_band` true, and the second run exits 1 with the row of `typesafe/jev-1.14` holding `gateway_within_band` false

#### Scenario: No decision model is configured
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` runs the day of 2026-12-16 with no `DEVOPS_CLI_AI_DECISION_MODEL` and no `ai.decision_model` in the settings, with the 395,030-token row of `typesafe/jev-1.14` billed `0.0165` USD and no gateway spend
- **THEN** the command exits 1 and the row of `typesafe/jev-1.14` holds `gateway_within_band` false

### Requirement: The gateway check stays for every other model and for a recorded decision model
The gateway band check SHALL apply unchanged to each model of the day that is not the model of `ai.decision_model`, and to the model of `ai.decision_model` when its gateway spend is not zero. The band of an upper-bound price SHALL stay, and so SHALL the check of a model that only one side of the day records.

#### Scenario: Another model has a gateway shortfall while a decision model is configured
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` runs `devops ai spend reconcile-openrouter --day 2026-12-11 --format json` with `DEVOPS_CLI_AI_DECISION_MODEL` set to `typesafe/jev-1.14`, the two Activity rows of 2026-12-11, and the gateway spend `0.1283` USD of `deepseek/deepseek-v4.1-flash` and `0.7768` USD of `deepseek/deepseek-v4.1-flash-1214`
- **THEN** the command exits 1 and the row of `deepseek/deepseek-v4.1-flash-1214` holds `gateway_within_band` false, as the run of that day without `ai.decision_model` gives

#### Scenario: The decision model has a nonzero gateway shortfall
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` runs a day with `DEVOPS_CLI_AI_DECISION_MODEL` set to `typesafe/jev-1.14`, an Activity row of `typesafe/jev-1.14` with 11,904,762 prompt tokens billed `0.50` USD, and a gateway series of `typesafe/jev-1.14` with the value `0.40`
- **THEN** the command exits 1, `within_tolerance` is false, and the text report marks the row of `typesafe/jev-1.14` with `[GATEWAY OUT OF BAND]`

#### Scenario: A model that reads a gateway spend within the band
- **WHEN** the same test raises the gateway series of `typesafe/jev-1.14` to `0.49` USD against the billed `0.50` USD
- **THEN** the command exits 0 and the row of `typesafe/jev-1.14` holds `gateway_within_band` true

### Requirement: The report names the skipped gateway check
A model row whose gateway check the command skipped SHALL hold `gateway_check_skipped` true in the JSON output, and the text row of that model SHALL hold `[NO GATEWAY RECORD]`. Every other model row SHALL hold `gateway_check_skipped` false. The help text of the option `--tolerance` SHALL name the exception of `ai.decision_model`.

#### Scenario: The JSON and the text report of the 2026-12-16 day
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` runs the day of 2026-12-16 with `DEVOPS_CLI_AI_DECISION_MODEL` set to `typesafe/jev-1.14`, first with `--format json` and then with the default format
- **THEN** the JSON row of `typesafe/jev-1.14` holds `gateway_check_skipped` true and `gateway_within_band` true, and the text line of `typesafe/jev-1.14` holds `[NO GATEWAY RECORD]` and no `[GATEWAY OUT OF BAND]`

#### Scenario: A model that keeps the check holds no skip
- **WHEN** the test runs the day of 2026-12-11 with `DEVOPS_CLI_AI_DECISION_MODEL` set to `typesafe/jev-1.14` and the gateway spend `0.1283` USD and `0.8419` USD
- **THEN** the command exits 0 and each row of the JSON output holds `gateway_check_skipped` false

#### Scenario: The help of the tolerance option names the exception
- **WHEN** a test runs `devops ai spend reconcile-openrouter --help` and `uv run devops docs check` runs
- **THEN** the help of `--tolerance` names `ai.decision_model`, the description of the option in `docs/commands/ai.md` holds the same text, and both commands exit 0

## MODIFIED Requirements

### Requirement: Daily reconciliation fails over 5 percent
The command MUST exit 1 when the gateway spend of a model and its billed `usage` differ by more than 5 percent of the billed `usage`, with a floor of 0.01 USD. A model that only the gateway records, or that only OpenRouter bills, differs by its whole spend. The one exception is the model that `ai.decision_model` names while its gateway spend is zero ("The decision model without a gateway record passes the gateway check").

#### Scenario: Spend is 15 percent low
- **WHEN** A unit test calls the reconciliation for `2026-11-17` with the activity total `6.92` USD and the gateway spend `3.50` USD and `2.35` USD for the two billed models.
- **THEN** The command exits 1 and prints a message with both totals and their percentage difference.

#### Scenario: A model that only one side knows
- **WHEN** A unit test gives the gateway a series of a model that has no Activity row, and in a second run gives OpenRouter a billed model, other than the model of `ai.decision_model`, that has no gateway series.
- **THEN** The command exits 1 in each run and the JSON output names that model with `gateway_within_band` false.
