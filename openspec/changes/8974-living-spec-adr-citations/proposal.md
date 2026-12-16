# Proposal: #8974

## Why

The invariant test `tests/invariants/test_adr_superseded_citations.py` finds a citation of a superseded ADR in `src`, `tests`, `.github`, `k8s/devops`, `docs` and `.agents/skills` (`_SCANNED`, line 18). It does not read `openspec/specs/` (#8974). A living spec states the rules that each change must keep, so a citation in it is a rule that the reader follows (`tests/invariants/test_adr_superseded_citations.py:3-5`). A rule that cites a superseded record sends the reader to a record that `docs/adr/README.md` says is not amended.

On `origin/main` at `ce1565227` (2026-12-16), the regex of the test finds 56 citations of superseded records on 41 lines in 15 files under `openspec/specs/`. A script in `.data/agent/scratch/` that calls `_superseded_numbers()` and `_cited()` of the test counted them. There are three kinds:

1. **Rule citations.** The text cites a record that a later record replaced, and the record in force holds the rule now. `decision-steps` and `decision-workflows` (Purpose lines) cite ADR 0019 and ADR 0020, and ADR 0044 replaced both. The `decision-workflows` requirement "A point has its bar before it is built" names "the catalogue of ADR 0020", and `docs/roadmap/decision-points.md` holds that catalogue (`docs/adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md:55`). `roadmap-item-labels` cites ADR 0002 for the never-revert rule, and ADR 0042 restates it (`docs/adr/0042-issues-labels-and-body-records-hold-roadmap-state.md:37`). `roadmap-owner-question` cites ADR 0016 for the status family, and ADR 0016 is superseded by ADR 0042. `roadmap-state/store` (Purpose) cites ADR 0021 for the Valkey store, and ADR 0047 replaced it. `research-store` cites ADR 0028 (Purpose line, and the scenario of the requirement "Bounded notice feed ingestion"), and ADR 0066 holds the payload and the expiry now (`docs/adr/0066-research-tools-use-qdrant-and-scoped-tokens.md:42-43`).
2. **A requirement that asks for text in a superseded record.** `ci-freshness` requires that ADR 0014 no longer names the removed Dependency Freshness job and names the homelab Renovate instance. ADR 0014 is superseded by ADR 0043, and `docs/adr/README.md` says: do not amend a superseded record. #7564 removed the same kind of clause from `roadmap-job-grades` (`git grep -n -E "ADR[ -]?0*(14|21)\b" -- openspec/specs/roadmap-job-grades` prints no line on `ce1565227`), but it left the clause of `ci-freshness`.
3. **History and examples.** The citation is a scenario input of an ADR check (`adr-records`, `adr-rumdl-hook`, `roadmap-alternatives/adr`, `roadmap-alternatives/inventory`, `roadmap-alternatives/verdicts`), a past consolidation (`adr-records`, `adr-0060-renovate-pins`, `merge-gate-adr`) or a past supersession (`roadmap-resolve`). The number must stay as it is.

The issue is from 2026-12-06. Since then, #7564 removed the kind 2 lines of `roadmap-job-grades`. Three more files hold citations: `adr-0060-renovate-pins` and `adr-rumdl-hook` (kind 3), and `research-store` (kind 1, because ADR 0066 replaced ADR 0028 on 2026-12-10). The issue asks for them ("Move the lines that the test then finds too").

## What Changes

- **The scan.** `tests/invariants/test_adr_superseded_citations.py` adds `openspec/specs` to `_SCANNED`. A new test asserts that the scan reads `openspec/specs/decision-steps/spec.md`. It fails on the `_SCANNED` of `origin/main`. A second new test checks each exception entry for a file under `openspec/specs/`. The entry must name a file that exists, a record that the file still cites, and a reason.
- **Kind 3 exceptions.** `_HISTORY_EXCEPTIONS` gets one entry for each file and record of kind 3, with a reason and no line number (the form that #8552 added).
- **Kind 1, Purpose lines.** The Purpose lines of `decision-steps`, `decision-workflows`, `roadmap-state/store` and `research-store` cite the record in force. They change in place in this pull request, because OpenSpec ignores a delta Purpose for a spec that exists (`node_modules/@fission-ai/openspec/dist/core/specs-apply.js:252-268`, warning `delta Purpose ignored`).
- **Kind 1, requirements.** MODIFIED deltas move the citation in `decision-workflows` ("A point has its bar before it is built"), `roadmap-item-labels` ("The Status writer guards an equal label") and `roadmap-owner-question` ("The open frame is the marker and no status label is added"). In `research-store`, the title of a scenario of "Bounded notice feed ingestion" cites ADR 0028. A MODIFIED delta must keep the title of each scenario (`openspec validate --strict` fails with `omits scenario(s) the current spec still has`), so a REMOVED delta and an ADDED delta replace the requirement with "Notice feeds ingest within a byte limit", which cites ADR 0066.
- **Kind 2.** A REMOVED delta and an ADDED delta of `ci-freshness` replace the requirement "Schedule comment and ADR updated" with "Schedule comment removed". The new requirement drops the clause on ADR 0014 and keeps the other clauses. A MODIFIED delta would keep the title "Schedule comment and ADR after removal" of its scenario.
- **Documents.** `docs/adr/README.md` and a MODIFIED delta of the `adr-records` requirement "Code, tests and workflows cite the record in force" name `openspec/specs/` as a scan root.

The change alters the text of living specs. It adds no behavior that a consumer observes, but the issue asks for the deltas, so the change has them. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `adr-records`: the requirement "Code, tests and workflows cite the record in force" names `openspec/specs/` and the exception form. Two scenarios are new.
- `ci-freshness`: the requirement "Schedule comment and ADR updated" is replaced by "Schedule comment removed", which holds no clause on ADR 0014.
- `decision-workflows`: the scenario of "A point has its bar before it is built" names `docs/roadmap/decision-points.md`.
- `research-store`: the requirement "Bounded notice feed ingestion" is replaced by "Notice feeds ingest within a byte limit", with the same text and a scenario title that cites ADR 0066.
- `roadmap-item-labels`: "The Status writer guards an equal label" cites ADR 0042.
- `roadmap-owner-question`: "The open frame is the marker and no status label is added" cites ADR 0042.

The Purpose lines of `decision-steps`, `decision-workflows`, `roadmap-state/store` and `research-store` change in place, with no delta.

## Impact

- A pull request that supersedes a record now finds each citation of that record in a living spec when it runs the invariant test. Before this change, the test passed on a living spec that cited the old record.
- A living spec that cites a superseded record for a scenario input or a past event needs an exception entry in the test, with a reason.
- No `src/` path changes, and no command, setting or manifest changes.
- `docs/adr/README.md` and the `adr-records` spec name the new scan root.

## Feasibility

- The premise holds on `ce1565227`. `tests/invariants/test_adr_superseded_citations.py:18` reads `_SCANNED = ("src", "tests", ".github", "k8s/devops", "docs", ".agents/skills")`, with no `openspec/specs`. With `openspec/specs` added, the scan finds 56 citations on 41 lines in 15 files (the census of the test, run through `.data/agent/scratch/scan.py`). The baseline passes: `uv run pytest -n 2 tests/invariants/test_adr_superseded_citations.py tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_adr.py` gives `153 passed`.
- The record in force of each kind 1 citation comes from `superseded-by` in the front matter of the old record. ADR 0019 and ADR 0020 give `["0044"]`, ADR 0016 gives `["0042"]`, ADR 0021 gives `["0047", "0048", "0049"]` and ADR 0028 gives `["0066"]`. ADR 0002 gives `["0015"]`, and ADR 0015 gives `["0059"]`, which does not hold the never-revert rule. ADR 0042 restates it ("Never-revert rule (restated from ADR 0002)", `docs/adr/0042-issues-labels-and-body-records-hold-roadmap-state.md:37`).
- ADR 0047 holds the rules of the Valkey store `valkey-roadmap` (`docs/adr/0047-valkey-keys-are-coordination-keys-or-cache-keys.md:61`), and ADR 0066 holds the six payload fields and the expiry of the research collection (`docs/adr/0066-research-tools-use-qdrant-and-scoped-tokens.md:42-43`).
- The kind 2 clause cannot move to a record in force. `grep -c -i renovate docs/adr/0043-*.md` gives 0, so ADR 0043 does not name Renovate. No test reads the text of ADR 0014: `git grep -n -E "\b0014\b" -- tests ':!tests/fixtures'` finds only seeds of the ADR tests and the unrelated rule ID `KSV-0014`.
- OpenSpec 2.4.1 (`package.json:6`) ignores a delta Purpose for a spec that exists: `node_modules/@fission-ai/openspec/dist/core/specs-apply.js:252-268` warns `delta Purpose ignored; <spec> already has one`. So the Purpose lines change in place.
- The deltas conflict with no other active change. The active changes (10047, 7497, 9822 and 9954) hold deltas for `roadmap-service-alerts`, `project-metrics-dashboard`, `repos-drift-alerts`, `repos-onboard`, `github-settings-opentofu`, `tf-github-agent-guard`, `argo-workflow-templates` and `k8s-argo-late-pod-check`. None of them is a capability of this change (`openspec/config.yaml:28`).
- The census of the set is the test itself. The set is each citation of a superseded record in a file under `openspec/specs/`, not the examples of the issue. The first group of the tasks runs it, and each member is decided as moved, removed or allowed with a reason.

## Existing Tool Considered

No open tool covers this. `openspec validate --strict` checks the structure of specs and deltas, and it has no rule for the status of an ADR. The alternatives check of 2026-12-07 in the issue body records `not-applicable` (class test, no model call, `Tool: none found`). The change widens the existing pytest invariant, which reads the MADR front matter through `devops_cli.roadmap.adr.adr_of`, and it adds no dependency. The cost to build instead of a tool is one list entry and two small tests, about 2 hours of agent time and fewer than 30,000 tokens. The change deletes no internal code.
