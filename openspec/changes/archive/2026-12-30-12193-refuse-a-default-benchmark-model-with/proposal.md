# Refuse a benchmark default model that holds a URL password

## Why

`devops ai benchmark` checks each entry of `--models` with `_refuse_unsafe_entry` (#12161), but it
returns the configured default model `ai.model` from `parse_model_list` with no check
(`src/devops_cli/ai/benchmark/model_spec.py:82`). A person who writes a full URL with a user name
and a password into `ai.model` by mistake gets the user name and the password printed as the model
name in the terminal and saved in the run record.

A second gap has the same effect: an endpoint whose password holds a slash passes
`validate_http_url` (`src/devops_cli/http/urls.py:41`), because the text before the slash reads as
a valid host and port, so the refusal does not see the at-sign of the userinfo that comes later.
The label then shows the password digits as the server name.

## What Changes

- `parse_model_list` in `src/devops_cli/ai/benchmark/model_spec.py` refuses a default model with
  the same rules as an entry of `--models`, and names the setting `ai.model` in the error, with no
  part of its value.
- The endpoint check of `_refuse_unsafe_entry` refuses an endpoint that holds an at-sign after its
  authority, for a `--models` entry and for the default model, because the authority text ended
  inside a password-like part.
- Two error messages in `src/devops_cli/lang/en/errors.py` name `ai.model` instead of a `--models`
  entry position, and the generated command documentation is regenerated.
- Tests in `tests/ai/benchmark/test_model_list_refusal.py` and
  `tests/ai/mcp/test_ai_benchmark_mcp_tool.py` cover the default model, the plain tagged name, the
  later at-sign and the MCP tool `ai_benchmark` with no `models` value.

## Capabilities

- **New Capabilities**: none
- **Modified Capabilities**: `ai-benchmark`

## Impact

`src/devops_cli/ai/benchmark/model_spec.py`, `src/devops_cli/lang/en/errors.py`, the generated
docs under `docs/`, and the two test files above. `devops ai benchmark` and the MCP tool
`ai_benchmark` refuse an unsafe `ai.model` before any request and before `resolve_ai_endpoint`.

## Feasibility

**Premise verdict:** holds

Confirmed against the checkout:

- `src/devops_cli/ai/benchmark/model_spec.py:82` returns `[default_model]` with no call of
  `_refuse_unsafe_entry`.
- `src/devops_cli/commands/benchmark.py:226` passes `settings.ai.model` as the default model, so the
  returned value reaches the model label, the terminal output and the saved run.
- `src/devops_cli/http/urls.py:41` validates an endpoint with the `HttpUrlStr` type only, so an
  endpoint whose password holds a slash passes the check.
- The MCP tool `ai_benchmark` hands the command to the command dispatcher
  (`tests/ai/mcp/test_ai_benchmark_mcp_tool.py:165`), so the command's own check covers the tool
  call that gives no `models` value.

## Existing Tool Considered

The alternatives check of #12193 returned none: no open, maintained library validates a benchmark
default model or refuses a URL that holds credentials. The change adds a check to the project's
existing `parse_model_list` and `_refuse_unsafe_entry` functions, and builds no new component.
Cost of building and keeping it: about 30 minutes to write and review about 80 lines of code and
tests. The change deletes no internal code; it moves the existing check of `_refuse_unsafe_entry`
behind a message parameter so both input paths share it.

The change fits one pull request.
