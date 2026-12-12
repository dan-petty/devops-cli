# Design

## Context

See `proposal.md` - Why. `_record_cli_failure` writes the masked message in `cli.error` at `src/devops_cli/core/cli.py:131`, and the tracer writes the same text in `error.message` at `src/devops_cli/telemetry/tracer.py:1333`. Both run for the leaf command span: `_record_cli_failure` runs in the `except` of `_execute_traced_cli_command`, and the tracer runs in the `except` of `trace_span` after the command re-raises. The group span gets no message: `_delegate` raises `typer.Exit(exit_code)` with no cause, so `_populate_exception_span_attributes` keeps the `error.type` that the caller set and writes no `error.message`.

## Goals / Non-Goals

**Goals:**

- One `error.message` on the span of a failed command, with no `cli.error`.
- The spec, the generated telemetry page and the tests name the convention name.
- A caller that still sends `cli.error` keeps the value under `error.message`.

**Non-Goals:**

- Move the live Grafana saved queries; the post-release step of `tasks.md` does that.
- Migrate `error.message` to another name. The signal of #9324 and the existing tracer use `error.message`.

## Decisions

- **`_record_cli_failure` writes `error.message`.** It already computes the masked message for the `subcommand_failed` event, so the write uses a value that exists at that point. The tracer writes the same key and value when the exception leaves `trace_span`; the SDK keeps one attribute. The write makes the command span carry the convention name even if the tracer path changes.
- **Keep `_ATTRIBUTE_NORMALIZATION["cli.error"] = "error.message"`.** A caller that still starts a span with the legacy name gets the convention name, as `tests/core/test_telemetry_deduplication.py:44` proves.
- **The delta modifies "Code gives the semantic convention name to a span that started", not "A span holds one name for each value".** The exception text is in the first requirement at `openspec/specs/command-telemetry/spec.md:475`; the second holds no `cli.error`. The issue names the second, and the repository shows the first.
- **The live saved queries move after the release.** This repository holds no dashboard, alert rule or saved query, and no tracked file of dan-petty/homelab names `cli.error` (dan-petty/homelab#1376). Only a live Grafana saved query can name it.

## Rejected alternatives

- **Write nothing and let the tracer write `error.message`.** The CLI still computes the masked message for the event (`src/devops_cli/core/cli.py:120-131`), and the spec requires a caller of `set_attribute` on a started span to use the convention name. The explicit write keeps the command span self-contained.
- **Remove the legacy mapping.** `src/devops_cli/telemetry/tracer.py:674` maps `cli.error` to `error.message`, and `tests/core/test_telemetry_deduplication.py:44` holds the proof. Without the mapping, a caller that sends the old name would export the old name, which the spec forbids.
- **Move the homelab queries in this change.** `git grep -lF cli.error` outside `openspec/changes/archive` finds only this repository's code, spec, docs and tests, and the homelab tree holds no `cli.error` reference.

## Risks / Trade-offs

- [A live Grafana saved query that searches `span.cli.error` returns no data after the release] -> No tracked homelab file names `cli.error`. The post-release step of `tasks.md` lists the live saved queries and moves each one to `error.message`.
- [`error.message` is incubating and deprecated in `opentelemetry-semantic-conventions` 0.66b3] -> The project already writes it and the signal of #9324 names it. A later change can move to a domain-specific name; this change does not change the name.
- [A caller still sends `cli.error`] -> The legacy mapping keeps the value under `error.message`, and the dedup test holds the mapping.

## Open Questions

- Should the project move from the incubating, deprecated `error.message` to a domain-specific error message attribute? The signal of #9324 and the existing tracer use `error.message`, so this change keeps it and leaves the migration to a later item.
