---
status: accepted
date: 2026-12-06
decision-makers: [owner]
issue: 7222
amends: ["0049"]
body-hash: 9f37b1ad99bf6c7d43de5cc8aece40839f1a4dcecaa66c68c089df38904b583f
---

# Ready mark needs passed checks and draft readiness

## Context and Problem Statement

`AW-G3` in [agentic-jobs](../guidelines/agentic-jobs.md) and section `Steps and verdicts` of [ADR 0049](0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md) state that a model verdict never marks a pull request ready. That text conflicts with rule 6 of [AGENTS.md](../../AGENTS.md) and the mergeable ready rule of [roadmap-pr-review](../../openspec/specs/roadmap-pr-review/spec.md), which require draft pull requests to become ready once checks pass and draft readiness holds.

## Decision Drivers

- Keep one rule for marking a draft pull request ready across guidelines, ADRs, and OpenSpec specs.
- Keep model verdicts non-destructive: a verdict alone never closes an issue and never merges.

## Considered Options

- **Ready mark needs passed checks and draft readiness**: chosen.
- **Keep AW-G3 and ADR 0049 unchanged**: rejected, because they contradict rule 6 of AGENTS.md and the roadmap-pr-review spec.
- **Let a model verdict alone mark ready**: rejected, because that skips passed checks and draft readiness.

## Decision Outcome

Amends section `Steps and verdicts` of [ADR 0049](0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md): a model verdict alone never closes an item, never approves, and never merges. A verdict can hold a draft. The ready mark requires passed checks and draft readiness, and the verdict is one input of it.

### Consequences

- Good, because `AW-G3`, [ADR 0049](0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md), [AGENTS.md](../../AGENTS.md), and [roadmap-pr-review](../../openspec/specs/roadmap-pr-review/spec.md) state one consistent ready rule.
- Good, because no model verdict closes an issue or merges a pull request on its own.

### Confirmation

`tests/invariants/test_adr_records.py`, `tests/roadmap/test_roadmap_adr.py`, and `uv run devops docs check` verify the ADR cross-links, body hash, and doc links.

## More Information

- [agentic-jobs](../guidelines/agentic-jobs.md)
- [roadmap-pr-review](../../openspec/specs/roadmap-pr-review/spec.md)
- [CONTEXT.md](../../CONTEXT.md)
- Issue #7222

## Status History

2026-12-06: Amends ADR 0049 section Steps and verdicts (#7222).
