# Design

## Context

See `proposal.md` - Why. `tests/invariants/test_adr_superseded_citations.py` reads the status of each record from the front matter (`_superseded_numbers`) and finds a citation with `_ADR` in the paths of `_paths()`. A citation passes when `(relative_path, number)` is a key of `_HISTORY_EXCEPTIONS` (`tests/invariants/test_adr_superseded_citations.py:30-32,75`). The scan has no root that holds `openspec/specs`, so no test reads a citation in a living spec.

## Goals / Non-Goals

**Goals:**
- Read each file under `openspec/specs/` in the superseded-citation test.
- Cite the record in force in each living spec that states a rule.
- Keep each citation that is a scenario input or a record of a past event, and say why.

**Non-Goals:**
- Change the active changes under `openspec/changes/` (the scan does not read them) or the archived changes.
- Change the rules of a record, or amend a superseded record.
- Add a check for the other fields of a spec.

## Decisions

- **One scan root.** `_SCANNED` gets `openspec/specs`. `_paths()` already reads each `.md` file below a root, so no other line of the scan changes. The `_SKIPPED` list keeps `openspec/changes/archive`, which `openspec/specs` does not hold.
- **One exception for each file and record, with a reason.** A kind 3 citation is a key `(path, number)` of `_HISTORY_EXCEPTIONS`, as #8552 made it. A key covers each citation of that record in that file, so another superseded record in the same file still fails. The key has no line number, so an edit above the line breaks nothing. The census of the test gives 24 keys for 8 files (`adr-0060-renovate-pins`, `adr-records`, `adr-rumdl-hook`, `merge-gate-adr`, `roadmap-alternatives/adr`, `roadmap-alternatives/inventory`, `roadmap-alternatives/verdicts` and `roadmap-resolve`).
- **A guard for the exception of a living spec.** A new test reads each key under `openspec/specs/`. The key fails when the file does not exist, when the file no longer cites the record, or when the reason is empty. An exception that nothing needs then goes, and the list does not grow stale. The test covers only the keys of `openspec/specs/`, because the other key (`docs/SELF_IMPROVEMENT.md`) is out of the scope of this issue.
- **Purpose lines change in place.** OpenSpec ignores a delta Purpose for a spec that exists (`specs-apply.js:252-268`), so the four Purpose lines (`decision-steps`, `decision-workflows`, `roadmap-state/store`, `research-store`) change in this pull request. `openspec archive` keeps them.
- **The record in force comes from `superseded-by`.** ADR 0019 and ADR 0020 point to ADR 0044. ADR 0016 points to ADR 0042. ADR 0021 points to ADR 0047, ADR 0048 and ADR 0049, and ADR 0047 holds the rules of the Valkey store `valkey-roadmap` (`docs/adr/0047-valkey-keys-are-coordination-keys-or-cache-keys.md:61`). ADR 0028 points to ADR 0066. ADR 0002 points to ADR 0015, which ADR 0059 replaced. Neither holds the never-revert rule, so the rule cites ADR 0042, which restates it.
- **One MODIFIED delta for each requirement.** A delta holds the whole requirement, with its scenarios, and changes only the citation or the clause. The `decision-workflows` scenario names `docs/roadmap/decision-points.md`, the file that ADR 0044 names as the catalogue.
- **A scenario title cannot change in a MODIFIED delta.** `openspec validate --strict` fails on a MODIFIED block that does not keep each scenario title of the current requirement (`node_modules/@fission-ai/openspec/dist/core/validation/validator.js:692`, message `omits scenario(s) the current spec still has`). So a requirement with a scenario title that cites a superseded record, or that no longer fits, goes with a REMOVED delta. An ADDED delta adds its replacement under another name. OpenSpec refuses the same name in both sections (`Requirement present in both ADDED and REMOVED`).
- **The kind 2 clause goes.** The `ci-freshness` requirement "Schedule comment and ADR updated" is replaced by "Schedule comment removed". The new requirement keeps the clause on the schedule trigger and the schedule comment and its scenario, and holds no clause on ADR 0014.
- **`research-store` takes the same path.** The scenario "JSON and RSS feed items upsert with ADR 0028 payload and expiry" cites ADR 0028 in its title. The replacement "Notice feeds ingest within a byte limit" holds the same text and cites ADR 0066, which holds the six payload fields and the expiry.
- **The Purpose of `adr-0060-renovate-pins` is history.** The line says that ADR 0060 supersedes ADR 0027 and ADR 0040. It is a record of a past consolidation, so it keeps the numbers and gets two exception entries.

## Rejected alternatives

- **Rewrite the history citations.** A scenario of `roadmap-alternatives/adr` gives `ADR 0001 has superseded-by: ["0002"]` as an input of the check that leaves out a superseded record (`openspec/specs/roadmap-alternatives/adr/spec.md:39-40`). A rewrite to a record in force changes the input, and the scenario then tests another case. The consolidation records (`adr-records` lines 60 and 69, `merge-gate-adr` lines 5-11) name the records that they superseded, so a rewrite would make them false.
- **Skip each file of `openspec/specs/` in `_SKIPPED`.** The comment at `tests/invariants/test_adr_superseded_citations.py:30-31` says that a history exception never skips a whole file and never uses a line number. A skip also hides a rule citation that a later edit adds to the same file. The key `(path, number)` hides only the record that the file cites as history.
- **Put the scope in #8552.** `uv run devops gh issue view 8552 --json state` prints `CLOSED`, and its pull request is merged, so it takes no new scope.
- **Move the kind 2 clause to ADR 0043.** `grep -c -i renovate docs/adr/0043-*.md` gives 0, so ADR 0043 does not name the Renovate instance. A clause on a record in force that does not hold the fact would send a reader to a record that does not say it.
- **A delta Purpose in place of an edit in place.** `specs-apply.js:264-267` warns `delta Purpose ignored` and keeps the existing Purpose, so the Purpose line would keep ADR 0019.
- **A MODIFIED delta for `ci-freshness` and `research-store`.** The run of `uv run devops openspec validate 8974-living-spec-adr-citations --strict` on a MODIFIED block with a changed scenario title ended `ERROR ... omits scenario(s) the current spec still has`. A MODIFIED block that keeps the title leaves `ADR 0028` in the title of the `research-store` scenario, and leaves a requirement named "Schedule comment and ADR updated" with no ADR clause.
- **Edit the requirements of the living specs in place, with no delta.** `openspec/config.yaml:28` asks for MODIFIED, REMOVED or RENAMED for an existing requirement, and the issue asks for the deltas.
