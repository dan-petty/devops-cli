## MODIFIED Requirements

### Requirement: ADR records the five owner decisions with dates, limits, and stable anchors

`docs/adr/0038-owner-decisions-on-what-agents-may-do.md` SHALL use MADR 4 format (`status: accepted`, `decision-makers: [owner]`, `issue: 4787`, matching `body-hash`), list Decisions 1 through 5 under `### Decision 1` through `### Decision 5` headings inside `## Decision Outcome` with each decision's date and limit, and reference the `'Only a person'` paragraph of `AGENTS.md` without copying its list.

#### Scenario: ADR invariants and index validate

- **WHEN** `uv run pytest -n 4 tests/invariants/test_adr_records.py` and `uv run devops docs check` run
- **THEN** both exit 0 and `docs/adr/README.md` indexes ADR `0038`

### Requirement: The pin policy ADR amends ADR 0013
The change SHALL record in `docs/adr/` an accepted ADR amending ADR `0013` (`issue: 5135`, `tracker: 5120`, `amends: ["0013"]`) stating that all four refs track `main` until the cutover (`#5134`), one Renovate group in `dan-petty/homelab` pins the devops `targetRevision`, prometheus `values` ref, dashboards ref, and image tags to one release tag after the cutover (`#6582`), and Image Updater keeps its `argocd` digest write-back with no `writeBackConfig`.

#### Scenario: ADR invariants and index pass
- **WHEN** `uv run pytest -n 4 tests/invariants/test_adr_records.py` and `uv run devops docs check` run
- **THEN** both pass with ADR `0013`'s `body-hash` unchanged, `amended-by` naming the new record, one dated `Status History` line added to ADR `0013`, and the new record listed in `docs/adr/README.md`
