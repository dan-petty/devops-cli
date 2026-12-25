---
status: accepted
date: 2026-12-05
decision-makers: [owner]
issue: 5243
tracker: 5233
supersedes: ["0005"]
body-hash: da3c90abed6443e98953da51d88bc4f3a8f94d547fbe458bde659a49bfa78f58
---

# Review findings come from tools, sandbox and checked facts

## Context and Problem Statement

[ADR 0005](0005-review-findings-come-from-tools-not-models.md) set the rule that review findings come from tools and checked facts, while models explain and plan. Parts of that record now disagree with the code: #4363 removed the lock file for binary pins in favor of the devtools image, #3827 added [ADR 0031](0031-review-scanners-run-in-the-runner-pod.md) for direct scanner execution inside runner Job pods, `load_matched_kb_manuals` (`src/devops_cli/ai/kb.py`) reads versioned knowledge-base manuals directly, and `src/devops_cli/commands/ai_ingest.py` still defines all four legacy ingest commands. This record supersedes ADR 0005 and restates each rule and rejected option that remains in force.

## Decision Drivers

- Deterministic tools and checked repository facts must produce every review finding, avoiding non-reproducible model sampling.
- Static scanners run without network access inside the sandbox, except in runner Job pods where seccomp blocks user namespaces.
- Knowledge-base manuals must state applicable tool versions and surface version skew as drift.

## Considered Options

- **Findings from tools and checked facts; models explain and plan**: chosen.
- **Keep model-generated findings and harden verification**: rejected, because majority voting and guards still kept deterministic false positives over valid rows.
- **Keep page-level embedding search as the review knowledge path**: rejected, because file-path queries and unversioned snippets missed the needed version facts.
- **Let model-written reference-exploit rules produce findings once their tests pass**: rejected, because rules fitted to one candidate produce unvetted noise until merged into the tested rule pack.
- **Vendor Semgrep registry rules or bundle the CodeQL CLI**: rejected, because license restrictions prohibit redistributing them in this public repository.
- **Remove the `devops ai ingest` commands `library`, `docs`, `index-libraries` and `query-library`**: deferred until a count of use shows that no person or job runs them.

## Decision Outcome

Chosen option: "Findings from tools and checked facts; models explain and plan", because static analyzers and versioned facts give repeatable findings while leaving explanation and grouping to bounded model calls.

- A finding exists only when produced by a pinned tool (including compilers and type checkers at the declared floor), an advisory database, a confirmed language or dependency fact at locked versions, a rule in devops-cli's tested rule pack, or a replayed sandbox observation.
- One `admission` function (`src/devops_cli/review/admission.py`) builds every finding and checks its location in the reviewed commit; only tools and people change the state of a finding.
- Tools run on a worktree of the reviewed commit at declared versions, with inline suppressions counted only when present at the base revision (`src/devops_cli/review/suppression.py`) and tool findings counted only after canary output matches.
- Each review tool runs in the sandbox with no option, config key, or MCP tool turning the sandbox off; the pod of a runner Job is the one exception, which [ADR 0031](0031-review-scanners-run-in-the-runner-pod.md) holds.
- Models correlate, explain, and plan from admitted findings; model output is stored apart from findings and has no field that can create, move, re-rate or change the state of a finding.
- Reference facts come from knowledge-base manuals declaring applicable versions (`load_matched_kb_manuals`), with mismatched versions reported as drift.
- A remediation patch counts only when both the producing tools (ignoring inline suppressions) and the base revision's mapped tests pass on the patched tree.

### Consequences

- Good, because all review rules in force align with current sandbox, admission, runner-pod, and knowledge-base implementations.
- Bad, because the four legacy `devops ai ingest` commands stay in the tree until telemetry confirms zero callers (#8437).

### Confirmation

- `tests/invariants/test_adr_records.py`, `tests/invariants/test_adr_superseded_citations.py`, `tests/docs/test_docs_adr_records.py`, and `tests/roadmap/test_roadmap_adr.py` verify body hashes, supersession links, length limits, citation hygiene, and the ADR token budget.

## More Information

- [ADR 0005](0005-review-findings-come-from-tools-not-models.md): prior record superseded by this decision.
- [ADR 0031](0031-review-scanners-run-in-the-runner-pod.md): direct scanner execution inside runner Job pods.
- [Code review admission](../../src/devops_cli/review/admission.py) and [suppression](../../src/devops_cli/review/suppression.py).

## Status History

- 2026-12-06 (#8242): `devops review verify` records `verified_by="agent"` when `is_agent_caller()` is true and `verified_by="human"` when a person runs it. Review history (`ai/review/history.py`) and the feedback exporter (`ai/review/exporter.py`) count an agent verdict in neither tier: a second agent check does not promote it, and only a human verdict is ground truth.
- 2026-12-14: Fact out of date: the `ai ingest` commands (`src/devops_cli/commands/ai_ingest.py`) are removed (#8437).
- 2026-12-15: Fact out of date: ADR 0076 supersedes ADR 0031 and moves direct scanner execution to the scan Job (#8730).
- 2026-12-24: Fact out of date: ADR 0081 supersedes ADR 0076. No review runs a tool outside the sandbox, and a review in a runner pod starts none (#11298).
