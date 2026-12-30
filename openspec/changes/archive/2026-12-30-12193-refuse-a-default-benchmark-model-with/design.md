# Design

## Context

See `proposal.md` for the motivation. `parse_model_list` (`src/devops_cli/ai/benchmark/model_spec.py:66`)
already refuses an unsafe `--models` entry through `_refuse_unsafe_entry`
(`src/devops_cli/ai/benchmark/model_spec.py:39`). The default model branch returns
`[default_model]` with no check, and `validate_http_url`
(`src/devops_cli/http/urls.py:41`) accepts an endpoint whose path holds an at-sign.

## Goals / Non-Goals

- Goal: one refusal function serves both the `--models` entries and the default model, each with a
  message that names its own input and holds no part of the value.
- Non-goal: change the MCP tool `ai_benchmark`. It hands the command to the command dispatcher
  (`tests/ai/mcp/test_ai_benchmark_mcp_tool.py:165`), so the command's own refusal covers it.
- Non-goal: validate the task-specific `tasks.embedding.model` default; this change covers `ai.model`.

## Decisions

### One check with a message scope

`_refuse_unsafe_entry` takes the message scope and the position. For a `--models` entry it raises
the existing messages, which name the entry position, with `field="models"`. For the default model
it raises two new messages in `src/devops_cli/lang/en/errors.py`:

- `benchmark_default_model`: "`ai.model` is not a model name with an http or https endpoint."
- `benchmark_default_model_endpoint_query`: "`ai.model` has a query or a fragment in its endpoint."

Both messages name `ai.model` and hold no part of the value. `parse_model_list` calls the same
function for the default model before it returns `[default_model]`. The caller
`src/devops_cli/commands/benchmark.py:226` calls `parse_model_list` before
`resolve_ai_endpoint` and before the first request, and `DevOpsCLIError` gives exit code 1
(`src/devops_cli/main.py:148`).

### The at-sign-after-authority check reads the endpoint text

The endpoint check keeps `validate_http_url` for the scheme, host and port, then reads the
endpoint text for an at-sign after the authority. The authority text starts after the `://` and
ends at the first `/`, `?` or `#`. An at-sign in the text after that point is refused, because the
authority text then ended inside a password-like part: `urlsplit` puts the later text in the path
and accepts the URL. Probe output of `validate_http_url` on an endpoint whose path holds an
at-sign: `https://example.com/a@b -> https://example.com/a@b`.

The check runs for `--models` entries and for the default model, with the same messages as the
other endpoint refusals.

### Rejected alternatives

- Check the default model only in `src/devops_cli/commands/benchmark.py`. Rejected: the parser is
  the shared entry point and the unit tests call `parse_model_list` directly
  (`tests/ai/benchmark/test_model_list_refusal.py:31`); a check in the command would leave the
  parser accepting an unsafe default.
- Refuse the later at-sign inside `validate_http_url` (`src/devops_cli/http/urls.py:41`). Rejected:
  that helper is shared with `ai.ollama_urls` and the `--servers` option, so a change there would
  narrow the accepted server URLs, which the issue does not ask for.

## Risks / Trade-offs

- A legitimate endpoint whose path holds an at-sign is now refused for `--models` and for the
  default model. The issue asks for this refusal, because the text cannot show where the authority
  ended. A user who needs such a path uses an endpoint with no at-sign.

## Open Questions

None.
