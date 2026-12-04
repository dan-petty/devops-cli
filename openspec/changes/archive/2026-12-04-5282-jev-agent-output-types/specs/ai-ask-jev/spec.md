## MODIFIED Requirements

### Requirement: The command asks one question and prints the typed answer
`devops ai ask-jev <kind> <question>... --context <text>` SHALL require non-empty `--context` as state, run through `build_agent` with an output model selected by `kind`, pass `CONST_AI_JEV_ASK_TIMEOUT_SECONDS` (10 s) in `ModelSettings`, map `[0.30, 0.70]` `noul` probabilities to `unsure`, and emit a JSON object or array under `--json`.

#### Scenario: A choice
- **WHEN** Jev answers a choice question with the option `bug` at probability 0.91
- **THEN** the output holds `Answer: bug`, `Probability: 0.91` and the token count, and the exit code is 0

#### Scenario: A yes/no as JSON
- **WHEN** the command runs with `--json` and Jev answers 0.83
- **THEN** the output is JSON with the answer `yes` and the probability 0.83

#### Scenario: Missing context is refused
- **WHEN** `devops ai ask-jev noul "Is it safe?"` runs without `--context`
- **THEN** the command exits with code 2 and sends no request

#### Scenario: Probability band prints unsure
- **WHEN** `noul` probabilities are `0.55`, `0.75`, and `0.25`
- **THEN** the answers are `unsure`, `yes`, and `no` respectively, each with its probability

#### Scenario: Multi-question noul and timeout
- **WHEN** `devops ai ask-jev noul "Q1" "Q2" --context "<text>"` runs
- **THEN** one request containing both questions is sent with 10 s timeout settings and both answers print in order

#### Scenario: Each kind gives its typed answer via Agent
- **WHEN** a test calls `ask_jev` for `choice`, `noul`, and `score` with `JevFake`
- **THEN** each call returns a `JevAnswer` containing the answer, probabilities, and token usage from `RunUsage`
