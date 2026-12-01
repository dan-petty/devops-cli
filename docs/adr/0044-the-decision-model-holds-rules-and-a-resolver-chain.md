---
status: accepted
date: 2026-11-29
decision-makers: [owner]
issue: 5239
tracker: 5233
supersedes: ["0019", "0020"]
body-hash: 9a6407b5521cb036bdaf972e53189dcf3ad079ce5c4129e2350a115d6718bd0a
---

# The decision model holds rules and a resolver chain

## Context and Problem Statement

TypeSafe Jev (`typesafe/jev-1.14`) answers short closed questions with calibrated probabilities and writes no text, so it cannot replace generation models directly. ADR 0019 and ADR 0020 split the rules across two amended records, used "fail open", lacked rule 7 ("Jev is never the security boundary"), and carried an inline point table where only part of the catalogue is registered. Consolidating both records updates rule 4 and rule 7, moves the catalogue out of `docs/adr/`, and frees alternatives token budget (`#5239`).

## Decision Drivers

- A point uses a deterministic rule ahead of a decision model wherever counts or rules already separate the outcomes cleanly.
- Cuts must be fitted on labelled data (prior cuts belong in `shadow` only) so guessed thresholds cannot gate production runs.
- Security boundaries cannot depend on a model whose input may contain untrusted repository or issue text.

## Considered Options

- **One decision-model record with resolver chains, external catalogue, rule-7 boundary, and prior-cut guard**: chosen.
- **Using Jev for generation steps or broad long-diff states (`#4320`, `#4323`)**: rejected, because three trials showed Jev cannot generate text or judge long diffs.
- **Guessing or hardcoding thresholds outside `shadow` mode**: rejected, because guessed cuts caused the `#4320`, `#4323`, and `#4282` trial failures.
- **Fixed uniform threshold across all questions before fitting**: rejected, because base rates vary and both per-question and shared fits must be reported across swapped halves.
- **Replacing the tool-using stage reviewer with Jev**: rejected, because Jev lacks read tools and evidence quotes (`open_findings`).
- **Putting the decision model ahead of deterministic rules or turning all points `on` whenever `ai.decision_model` is set**: rejected, because rules achieved zero errors in pilots 2 and 3 and benefit is measured per point.
- **Separate settings or metrics per pilot instead of `roadmap.decisions` and one bounded counter**: rejected, because one mapping validates registered points and bounds Prometheus cardinality.
- **Waiting for a newer Jev release instead of building on closed digests**: rejected, because short-digest framing and holdout fitting apply regardless of version.
- **Registering `implement.extension` Jev shadow resolver inside this record PR**: deferred until `#7381` ships the registry, questions, and cuts config.

## Decision Outcome

Chosen option: "One decision-model record with resolver chains, external catalogue, rule-7 boundary, and prior-cut guard", keeping every workflow boundary deterministic and every cut data-driven.

- **Decision points and resolver chain.** Each workflow point in `decision_registry.REGISTRY` defines typed questions (`Noul`, `Choice`, `Score`), an evidence digest builder, three action bands (`continue`, `review`, `flag`), and resolves in order: (1) proven deterministic rule, (2) decision model (`ai.decision_model`) when mode is `shadow` or `on`, (3) fallback (`fail back to the current behavior`) on error, timeout, missing answer, secret in digest, confidence under floor, or mode `off`. Generation models continue to write all plans, edits, comments, and findings.
- **Rules 1-7 in force.** (1) Pick closed outcomes, never write text; (2) tools extract short capped evidence digests; (3) bundle small questions into one `DecisionRequest` per point; (4) fit cuts on swapped labelled halves (`Thresholds` JSON files with a **prior cut in shadow** only; a fitted cut is required for `on`, and module-level cut constants for registered points are refused by tests); (5) act on `continue`, `review`, `flag`; (6) log shadow before `on`, **fail back to the current behavior**, and keep `off` default (`shadow` runs and logs without acting); (7) **Jev is never the security boundary** — keep a deterministic check for every outcome that Jev can choose (`#3694`, `#3700` track secret separation on runner pods).
- **Logging, bars, and observability.** **Decision logs keep hashes** and counts (digest counts directly, text fields as hashes; commands stay out of logs), paired with outcome records (`FitCase`) and `devops_cli_decision_point_total` (bounded per ADR 0020/0023/0044 series rules). Point **bars are written before the data** in the reviewed catalogue and checked against the dataset oracle before fitting.

### Consequences

- Good, because all live decision-model rules live in one concise record aligned with `decision_point.py`, `decision_table.py`, and rule 7 security policy.
- Good, because the reviewed catalogue tracks registered points and bars separately without inflating ADR word or token limits.
- Bad, because existing ADR 0019/0020 references in source and test files must migrate together with this supersession.

### Confirmation

`tests/invariants/test_adr_records.py`, `tests/invariants/test_adr_superseded_citations.py`, `tests/roadmap/test_roadmap_decision_table.py`, `tests/roadmap/test_roadmap_decision_step.py`, `tests/roadmap/test_roadmap_decision_point.py`, `tests/roadmap/test_roadmap_alternatives.py`, and `uv run devops docs check`.

## More Information

- Decision-point catalogue: [docs/roadmap/decision-points.md](../roadmap/decision-points.md).
- Workflow instruments and limits: `docs/TELEMETRY.md`, `openspec/specs/decision-workflows/spec.md`, `openspec/specs/decision-steps/spec.md`.
- Tracking issues: `#5239`, `#5233`, `#4847`, `#5272`, `#7381`.

## Status History

2026-11-29: Supersedes ADR 0019 and ADR 0020 (#5239).

2026-12-01: Fact out of date: the point `implement.extension` is gone with the task-group steps of the implement job (#8040).
