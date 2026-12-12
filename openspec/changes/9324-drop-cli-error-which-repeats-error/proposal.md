# Proposal: #9324

## Why

Issue #9324. The span of a failed command holds its masked error message two times: the tracer writes `error.message`, and `_record_cli_failure` writes the same text again in `cli.error` (`src/devops_cli/core/cli.py:131`). Each failed command therefore sends the message two times, and #9266 shrinks the spans of the Service for the trace size limit of Tempo. The `command-telemetry` spec names `cli.error` as the one exception to the rule that a span holds each value under its OpenTelemetry semantic convention name only; that exception is the duplicate.

## What Changes

- `_record_cli_failure` writes the masked message in `error.message` and writes no `cli.error`. It keeps the masked message in the `subcommand_failed` event.
- The `command-telemetry` delta removes the `cli.error` exception from "Code gives the semantic convention name to a span that started" and removes `cli.error` from "The span of a failed command names the error that its exit wraps".
- `src/devops_cli/docs/generator.py` changes the two `docs/TELEMETRY.md` rows that name `cli.error`, and `devops docs generate` writes the page.
- `tests/commands/test_failed_command_record.py` and `tests/ai/agents/test_security_sandbox_and_protection.py` read `error.message` and assert that no `cli.error` is on the span.
- `_ATTRIBUTE_NORMALIZATION` keeps the `cli.error` -> `error.message` mapping, so a caller that still sends the legacy name lands on the convention name.
- The span attributes are observable, so the change carries a delta for `command-telemetry`.
- No tracked file of dan-petty/homelab names `cli.error` (evidence in dan-petty/homelab#1376). Only a live Grafana saved query can name it, and this repository holds none.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `command-telemetry`: "Code gives the semantic convention name to a span that started" loses the `cli.error` exception, and "The span of a failed command names the error that its exit wraps" names the masked message in `error.message` only.

## Impact

- The attributes of the span of each failed command hold the masked message in `error.message` only, and the span is smaller. The status description and the `subcommand_failed` event keep the message.
- A live Grafana saved query that searches `span.cli.error` returns no data after the release until it moves to `error.message`. No tracked file of dan-petty/homelab names `cli.error`, so only a live saved query can be affected.
- A caller that still sends `cli.error` to `trace_span` keeps the value under `error.message` through `_ATTRIBUTE_NORMALIZATION`.

## Feasibility

Confirmed at `origin/main` c54bef23c and the installed packages:

- `_record_cli_failure` writes `span_h.set_attribute("cli.error", message)` at `src/devops_cli/core/cli.py:131`. A probe of the function with a `ValueError` that holds a GitHub token returned `{'cli.duration_seconds': 1.0, 'cli.status': 'error', 'cli.error': 'Failed connection with token=<masked-github-token>'}` and the `subcommand_failed` event with the same masked message.
- The tracer writes `attrs["error.message"] = clean_msg` at `src/devops_cli/telemetry/tracer.py:1333`, so the leaf command span gets the same masked text under the convention name when the exception leaves `trace_span`.
- `opentelemetry-semantic-conventions` 0.66b3 gives `ERROR_MESSAGE: Final = "error.message"` at `opentelemetry/semconv/_incubating/attributes/error_attributes.py:9` and marks it deprecated in favor of a domain-specific error message attribute. The project already writes `error.message`, and this change keeps that name; a later change can migrate the name.
- The exception text is at `openspec/specs/command-telemetry/spec.md:475`, in "Code gives the semantic convention name to a span that started". The requirement that the issue names, "A span holds one name for each value", holds no `cli.error`. The delta modifies the requirement that holds the text.
- `git grep -lF cli.error` outside `openspec/changes/archive` finds 8 files and 18 lines. The change edits 5 of them now: `src/devops_cli/core/cli.py`, `src/devops_cli/docs/generator.py`, `docs/TELEMETRY.md`, `tests/commands/test_failed_command_record.py` and `tests/ai/agents/test_security_sandbox_and_protection.py`. Its delta removes the exception from the living spec `openspec/specs/command-telemetry/spec.md` at archive. It keeps `src/devops_cli/telemetry/tracer.py:674` as the legacy mapping and `tests/core/test_telemetry_deduplication.py:44` as the proof of that mapping.
- The homelab tree holds no `cli.error` reference: `git grep -n 'cli\.error'` in dan-petty/homelab prints no line, and the pinned devops-cli dashboards v0.339.6 hold no `cli.error` use (dan-petty/homelab#1376). The live Grafana saved queries are not in any tree; the post-release steps in `tasks.md` check them.

## Existing Tool Considered

The alternatives check of 2026-12-12 in the issue body gives the verdict `none`: the searches found no tool that removes or renames duplicate span attributes. The OpenTelemetry conventions already give `error.message`, and the change deletes one `set_attribute` call and the spec exception. The cost to build a tool or code instead is zero tokens and zero time, because there is nothing to build: the change deletes code. The internal code that the change deletes is the `span_h.set_attribute("cli.error", message)` call in `_record_cli_failure` and the exception sentence in the `command-telemetry` spec.
