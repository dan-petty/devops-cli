# Proposal: #5284

## Why
`devops ai ask-jev` and the MCP tool `ai_ask_jev` (`src/devops_cli/ai/jev_ask.py`) violate five documented System One decision-model rules:
1. Omitting `--context` sends the question as the state, causing Jev to answer from weights rather than evidence.
2. Noul answers use a binary `0.50` cutoff (`CONST_AI_JEV_DEFAULT_BOOLEAN_THRESHOLD`), turning uncertain coin-flip probabilities (`0.30`–`0.70`) into `yes`/`no`.
3. Input sizing counts characters (`16_000`) instead of UTF-8 bytes against the `32_000`-byte long-context limit.
4. Calls inherit the 3600 s HTTP default instead of a 10 s `ModelSettings` timeout.
5. Calls allow only one question per request instead of batching independent `noul` questions on one context.

Closes #5284.

## What Changes
- Make `--context` / `-c` required in `devops ai ask-jev` (and `ai_ask_jev`) and refuse empty/whitespace context in `build_jev_request` before any request.
- Report `unsure` for `noul` probabilities in `[0.30, 0.70]` inclusive using constants `CONST_AI_JEV_ASK_NOUL_LOW_THRESHOLD` (`0.30`) and `CONST_AI_JEV_ASK_NOUL_HIGH_THRESHOLD` (`0.70`), removing `CONST_AI_JEV_DEFAULT_BOOLEAN_THRESHOLD` use from `jev_ask.py`.
- Enforce `CONST_AI_JEV_ASK_MAX_INPUT_BYTES` (`32_000` UTF-8 bytes) across state, questions, and criteria, reporting the byte count on error.
- Set a `10.0` s timeout (`CONST_AI_JEV_ASK_TIMEOUT_SECONDS`) on the Jev model and `DecisionModelSettings` of each `ask_jev` call.
- Support multiple `noul` questions in one request (`answer_1`..`answer_n`, single `answer` for one question) while refusing multiple questions for `choice` and `score`.
- Update help text, messages, the three `ask-jev` skill copies, and the MCP tool listing snapshot.

## Capabilities
- `ai-ask-jev` (modified): require `--context`, report `unsure` for `0.30`–`0.70` noul probabilities, count UTF-8 bytes against `32_000`, enforce 10 s timeout, and batch multiple `noul` questions.

## Impact
- `ask-jev` CLI and `ai_ask_jev` MCP tool now require `context` and accept one or more `question` values (`choice` and `score` stay single-question).
- Single-question `--json` output stays a single `JevAnswer` object; multi-question `--json` returns a list of `JevAnswer` objects in input order.
- Rollback: `git revert`.

## Feasibility
- Inspected `src/devops_cli/ai/jev_ask.py`, `src/devops_cli/ai/jev.py`, `src/devops_cli/commands/ai.py`, `src/devops_cli/ai/mcp/generator.py`, `src/devops_cli/config/constants.py`, and existing test suites. `DecisionModelSettings` already supports `"timeout"`, and `create_jev_model` / `decide_with_jev` already merge per-call `DecisionModelSettings`.

## Existing Tool Considered
- Uses existing `pydantic_ai` (`SystemOneModel`, `DecisionRequest`, `DecisionModelSettings`) and Typer/FastMCP tool generation; only the project validation, unsure band, byte counting, and CLI formatting live in project code.
