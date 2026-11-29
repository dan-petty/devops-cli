## MODIFIED Requirements

### Requirement: The command asks one question and prints the typed answer
`devops ai ask-jev <kind> <question>... --context <text>` SHALL require non-empty `--context` as the request state and SHALL ask Jev using a 10 s `ModelSettings` timeout (`CONST_AI_JEV_ASK_TIMEOUT_SECONDS`). For `noul`, it SHALL accept one or more questions in one request (`answer` for one, `answer_1`..`answer_n` for several), print `unsure` when the probability is between `0.30` and `0.70` inclusive (`yes` above `0.70`, `no` below `0.30`), and print each answer in input order. With `--json`, it SHALL print one JSON object for one question or a JSON array for several questions. `choice` and `score` SHALL refuse more than one question.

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

### Requirement: The command refuses an input that Jev must not get
The command SHALL exit non-zero, name the rule, quote no input and send no request when a question or context is empty, when an option or level does not belong to the kind, when the number of options or levels is out of bounds, when the combined UTF-8 byte length exceeds `CONST_AI_JEV_ASK_MAX_INPUT_BYTES` (`32_000`), or when the input holds a secret.

#### Scenario: A secret in the input
- **WHEN** the question holds a GitHub token
- **THEN** the exit code is not 0, the output says that Jev is a hosted model, and the gateway gets no request

#### Scenario: An input that is too large
- **WHEN** the question is longer than the bound
- **THEN** the exit code is not 0 and the gateway gets no request

#### Scenario: Multibyte input over the UTF-8 byte budget
- **WHEN** state and questions contain fewer than 16,000 characters but exceed 32,000 UTF-8 bytes
- **THEN** the command refuses the request with the byte count and sends no request

### Requirement: The MCP tool is generated from the command and is read-only
The server SHALL publish the tool `ai_ask_jev` with `readOnlyHint` true, in the `ai` domain. Its schema SHALL hold no `format` or `json` property, SHALL require `context`, `kind`, and `question`, and its input SHALL meet the same bounds as the command.

#### Scenario: The tool schema
- **WHEN** a client lists the tools
- **THEN** `ai_ask_jev` is read-only and its schema names the properties `kind`, `question`, `context`, `option`, `level`, `yes`, `no` and `dry_run` with `context`, `kind`, and `question` required
