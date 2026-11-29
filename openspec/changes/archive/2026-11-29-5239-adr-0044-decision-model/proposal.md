# Proposal: #5239

## Why
ADR 0019 and ADR 0020 split the decision-model rules across two amended records whose wording still says "fail open", permits un-fitted cuts outside shadow mode, lacks "Jev is never the security boundary", and embeds an inline point catalogue where only part of the listed points are registered.

## What Changes
- Add `docs/adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md` (`status: accepted`, `supersedes: ["0019", "0020"]`) consolidating the rules in force, including rule 7 ("Jev is never the security boundary"), rule 4 (fitted cuts for `on`, prior cut in `shadow` only), "fail back to the current behavior", hashed/count decision logs, and bars written before the data.
- Mark ADR 0019 and ADR 0020 `status: superseded` (`superseded-by: ["0044"]`) with dated `Status History` lines and update `docs/adr/README.md` and `src/devops_cli/config/constants.py`.
- Move the decision-point catalogue to `docs/roadmap/decision-points.md` and enforce in `tests/roadmap/test_roadmap_decision_table.py` that every registered point has an entry with its bar and no `src/devops_cli/roadmap/` module holds a module-level cut constant for a registered point.
- Rename `test_a_failed_request_raises_so_the_step_can_fail_open` to `test_a_failed_request_raises_so_the_step_can_fail_back` and move all active ADR 0019/0020 citations in `src/`, `tests/`, and `.github/` to ADR 0044.

## Capabilities
- `adr-records`: Consolidate ADR 0019 and ADR 0020 into ADR 0044, externalize the decision-point catalogue, enforce AST cut-constant prevention, and migrate live citations.

## Impact
- `docs/adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md`
- `docs/adr/0019-...md`, `docs/adr/0020-...md`, `docs/adr/README.md`
- `docs/roadmap/decision-points.md`
- `src/` and `tests/` files citing ADR 0019 / ADR 0020

## Feasibility
Confirmed against `docs/adr/README.md`, `decision_registry.py`, `decision_table.py`, `test_adr_records.py`, `test_adr_superseded_citations.py`, and `#7381` (already filed). Notice ADR 0041–0043 are already taken on `main`, so the next free record number is `0044`.

## Existing Tool Considered
MADR 4 (`https://adr.github.io/madr/`) and `docs/adr/README.md` cover record format and process; the repository AST and doc checks verify supersession, length, alternatives token budget, catalogue coverage, and cut constants (~4,000 tokens to build, ~400 tokens/quarter to maintain).
