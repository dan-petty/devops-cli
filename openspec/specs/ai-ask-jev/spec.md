# ai-ask-jev Specification

## Purpose
The command `devops ai ask-jev` and the MCP tool `ai_ask_jev` send one typed question to TypeSafe Jev and return the answer with its probability. The skill `ask-jev` tells an agent when to ask. A Jev answer is evidence, not a verdict.

## Requirements

### Requirement: The command asks one question and prints the typed answer
`devops ai ask-jev <kind> <question>... --context <text>` SHALL require non-empty `--context` as state, run through `build_agent` with an output model selected by `kind`, pass `CONST_AI_JEV_ASK_TIMEOUT_SECONDS` (10 s) in `ModelSettings`, map `[0.30, 0.70]` `noul` probabilities to `unsure`, and emit a JSON object or array under `--json`.

#### Scenario: A choice
- **WHEN** Jev answers a choice question with the option `bug` at probability 0.91
- **THEN** the output holds `Answer: bug`, `Probability: 0.91` and the token count, and the exit code is 0

#### Scenario: A yes/no as JSON
- **WHEN** the command runs with `--json` and Jev answers 0.83
- **THEN** the output is JSON with the answer `yes` and the probability 0.83

#### Scenario: Missing context is refused
- **WHEN** `devops ai ask-jev noul "Is it safe?"` *(example)* runs without `--context`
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

### Requirement: A failed call exits non-zero
The command SHALL exit non-zero, and print neither the key nor the input, when the gateway answers an error, does not answer, or answers a reply that does not match the question.

#### Scenario: The gateway answers 404
- **WHEN** the gateway answers HTTP 404
- **THEN** the exit code is not 0 and the output says that the gateway did not answer

### Requirement: A dry run sends no request
The option `--dry-run` of `devops ai ask-jev` SHALL make no request. It SHALL check the input as the real run does, and print the request with the key as a placeholder.

#### Scenario: A dry run
- **WHEN** the command runs with `--dry-run`
- **THEN** the output holds `POST` and the `/v1/systemone` address and the placeholder for the key, and the gateway gets no request

### Requirement: The MCP tool is generated from the command and is read-only
The server SHALL publish the tool `ai_ask_jev` with `readOnlyHint` true, in the `ai` domain. Its schema SHALL hold no `format` or `json` property, SHALL require `context`, `kind`, and `question`, and its input SHALL meet the same bounds as the command.

#### Scenario: The tool schema
- **WHEN** a client lists the tools
- **THEN** `ai_ask_jev` is read-only and its schema names the properties `kind`, `question`, `context`, `option`, `level`, `yes`, `no` and `dry_run` with `context`, `kind`, and `question` required

### Requirement: The skill tells an agent when to ask Jev
The skill `ask-jev` SHALL name the command and the tool, say when to ask and when not to ask, say that a secret never goes to Jev, and say that a Jev answer is evidence and not a verdict. It SHALL exist with the same text in `.claude/skills`, `.agents/skills` and `.kilocode/skills`.

#### Scenario: The skill roots are compared
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** the texts are equal and name `devops ai ask-jev` and `ai_ask_jev`

### Requirement: A rate limit and a capacity limit are retried
The Jev provider client SHALL retry a response with status 429 or 529 through `AsyncHTTPX2TenacityTransport`, with `wait_retry_after` over an exponential fallback and at most `CONST_AI_JEV_RETRY_ATTEMPTS` attempts. It SHALL log each retry with the status and the attempt. It SHALL NOT retry another status.

#### Scenario: A 429 and then a 200
- **WHEN** the first request answers 429 and the second answers 200
- **THEN** the client makes two attempts and returns the 200

#### Scenario: A 529 and then a 200
- **WHEN** the first request answers 529 and the second answers 200
- **THEN** the client makes two attempts and returns the 200

#### Scenario: A 400
- **WHEN** the request answers 400
- **THEN** the client makes one attempt and returns the 400

#### Scenario: Three 429 answers
- **WHEN** each of the three attempts answers 429
- **THEN** the client stops after three attempts and raises the error to the caller
