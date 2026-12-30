# Proposal

## Why

`devops ai benchmark --models` splits its value at each comma before it reads a URL, so a comma in the userinfo of a model endpoint makes extra entries, and an entry that holds a URL and no `model@` prefix becomes a model name that holds the password. The name then reaches the log, the terminal, the saved run and the default server (#12161). This refusal is the condition that the open draft pull request #12154 states for the finding of alert 1199 in `src/devops_cli/ai/benchmark/runner.py`.

## What Changes

- `parse_model_list` refuses, before it returns, an entry whose endpoint is not a valid HTTP or HTTPS URL, an entry whose endpoint holds a query or a fragment, and an entry whose model part holds `://`. It raises `ValueError` with a message that names the position of the entry and no text of the entry. The check reads no network address and sends no request.
- The endpoint check of a model entry calls the same URL validation helper that the `--servers` check uses. `_parse_server_list` in `src/devops_cli/commands/benchmark.py` calls that helper too, so the two options cannot disagree, and the command exits with the exit code of the `--servers` check.
- `devops ai benchmark` turns the refusal of `parse_model_list` into a `ValidationError` that names `models`, before the first request, so the error, the log and the terminal hold no part of the refused value.
- The MCP tool guard `_check_model_names_only` in `src/devops_cli/ai/mcp/generator.py` reads the comma list itself, so a model endpoint entry keeps its refusal that names `models` and does not become a `ValueError` of the parser.
- A model entry whose endpoint password holds `%2C` still parses and still labels as `model@host:port`; plain model names and `model@http://host:port` entries keep their behavior.

A devops command, its error messages and its exit code change, so the capability `ai-benchmark` carries a delta. No internal code is deleted: the string split of `--servers` moves into the shared helper.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ai-benchmark`: the requirements that a model entry of `--models` is accepted or refused before a request, and that a refusal names the entry and no part of its value.

## Impact

`src/devops_cli/ai/benchmark/model_spec.py` (the refusal and the shared URL helper), `src/devops_cli/commands/benchmark.py` (`_parse_server_list` and the refusal of `run_benchmark`), `src/devops_cli/ai/mcp/generator.py` (`_check_model_names_only`), `src/devops_cli/lang/en/errors.py` (two messages for `--models`), the generated documentation that `devops docs generate` writes, and tests under `tests/ai/benchmark/` and `tests/ai/mcp/`. No dependency changes.

The change fits one pull request.

## Feasibility

The premise holds on the tree at `origin/main`. A probe with CPython 3.15.3 ran `parse_model_list` and `model_label` with synthetic values, as the steps of #12161 give: the value whose userinfo password holds two commas gave the labels `['m@unknown', 'MIDX', 'BBB@unknown']`, and the value with a URL and no `model@` prefix gave one label that holds the user name and the full password. `src/devops_cli/ai/benchmark/model_spec.py:38` splits at each comma with `models.split(",")` before any URL is read, and `src/devops_cli/ai/benchmark/labels.py:35` shows the model part as it is. The same URL check that `--servers` uses is the `HttpUrlStr` adapter at `src/devops_cli/commands/benchmark.py:88`, which refuses a URL that is not HTTP or HTTPS and exits 1 (`tests/ai/benchmark/test_ai_benchmark.py:772`). The whole work is offline: a test doubles the HTTP client at the process edge and asserts the refusal before any request.

**Premise verdict:** holds

## Existing Tool Considered

The alternatives check in #12161 records the verdict `none` and no tool. Searches found URL parsing libraries (`urllib.parse`, `yarl`, `filter-url`), but none of them owns the refusal, the message, or the exit code of `--models`; the project parser must still decide which entry it refuses. The change keeps the project parser and adds the refusal check. The cost to build, keep and fix this check in the project is about 3,000 to 6,000 tokens and 1 to 2 hours of work. No internal code is deleted.
