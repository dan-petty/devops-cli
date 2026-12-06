# Proposal: #8476

## Why
The rules of `docs/adr/README.md` and the checks that hold them disagree. A record stays `status: proposed` after the build pull request archives the OpenSpec change of its issue, because `_hash_problems` skips a proposed record (`src/devops_cli/docs/adr_records.py:186`) and `Adr.in_force` reads only an accepted record (`src/devops_cli/roadmap/adr.py:142`). The page also claims more than the tests hold: `tests/invariants/test_adr_records.py` checks neither the forms of the `Status History` lines, nor the endings of the options, nor the `Confirmation` section, nor the headings of the template, and `tests/invariants/test_adr_superseded_citations.py` reads one line at a time, so it misses a citation whose number starts on the next line. #8476 reports the same gap.

## What Changes
- Add `active_change_issues(root: Path) -> frozenset[int]` and the keyword `active_issues` (no default) to `record_problems` in `src/devops_cli/docs/adr_records.py`. A record with `status: proposed` becomes a problem when its front matter names no `issue`, or when that issue has no active change folder `openspec/changes/<issue>-<slug>/`. The grammar is the existing `CONST_OPENSPEC_CHANGE_NAME_RE` of `src/devops_cli/config/constants.py`, which `CONST_OPENSPEC_CHANGE_DIR_RE` embeds and `src/devops_cli/roadmap/planned.py:36` compiles. The check reads the checkout and sends no request.
- This change carries a spec delta: `tests/invariants/test_adr_records.py` fails on a proposed record with no active change, which a consumer of the check observes.
- Search the whole text with one pattern in `tests/invariants/test_adr_superseded_citations.py` and count the line from the offset of the match, so a citation that wraps after `ADR` is found.
- Move the two wrapped citations of a superseded record that the new pattern reports: `src/devops_cli/roadmap/status_sync.py:23` cites ADR 0042, which restates the never-revert rule (`docs/adr/0042-issues-labels-and-body-records-hold-roadmap-state.md:37`), and `tests/invariants/test_hermetic_floor.py:232` cites ADR 0056, which restates the seam rule of ADR 0007.
- Add `.rumdl-adr.toml` and a second `rumdl-check` hook with the alias `rumdl-adr-template` to `.pre-commit-config.yaml`. It holds the headings of the template with MD043 for each record after ADR 0055.
- Correct `docs/adr/README.md`: the reach of the invariant test, the `issue` of a proposed record, the approval steps, one dated line for each fact, the two triggers of a supersession, what a stale count, path or command gets, a `deferred` option that names a tool, the `adopted.` ending, the form of a `Supersedes ADR` line, and the template check. The exact text is in `design.md`.
- Set `status: accepted` and `body-hash` on ADR 0027, ADR 0030 and ADR 0036, because their changes archived and no pull request set the final status. Their bodies stay as they are. The dependencies of #8476 that were to supersede them did not merge (see Feasibility).
- Update the Purpose lines of `openspec/specs/adr-records/spec.md` and `openspec/specs/adr-rumdl-hook/spec.md` in the commit that archives this change.

The three records change the set of records in force, so `adr_hash` changes and the checked items become due again. The 40 records in force hold 10,960 tokens of options, so `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` rises from 11,500 to 12,000 and its comment states the count and the total. Body words 0, alternatives tokens +514, tokens freed 0.

The change fits one pull request.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `adr-records`: an ADDED requirement for a proposed record and the active change of its issue, and the MODIFIED citation requirement, which now finds a citation whose number starts on the next line.
- `adr-rumdl-hook`: two MODIFIED requirements, for the file set of each of the two hooks, and an ADDED requirement for the heading structure of a record after ADR 0055.

## Impact
- `src/devops_cli/docs/adr_records.py`
- `tests/docs/test_docs_adr_records.py`, `tests/invariants/test_adr_records.py`, `tests/invariants/test_adr_superseded_citations.py`
- `src/devops_cli/roadmap/status_sync.py` and `tests/invariants/test_hermetic_floor.py`, for one citation each
- `.pre-commit-config.yaml`, `.rumdl-adr.toml`
- `docs/adr/0027-dependency-updates-come-from-self-hosted-renovate.md`, `docs/adr/0030-roadmap-steps-run-their-agent-apart-from-the-app-key.md`, `docs/adr/0036-the-stage-agent-runs-stock-coder-and-publish-checks.md`, and `src/devops_cli/config/constants.py`, for their status and the budget of the records in force
- `docs/adr/README.md`, `openspec/specs/adr-records/spec.md`, `openspec/specs/adr-rumdl-hook/spec.md`

## Feasibility
Confirmed against the checkout on `origin/main` (`c01a0c2c9`) with command output:

- `grep -l '^status: proposed' docs/adr/0*.md` gives 4 records: 0027 (issue 4905), 0030 (6601), 0036 (6705) and 0041 (7497). `ls openspec/changes` holds the active folder `7497-onboard-settings-opentofu` and no folder of 4905, 6601 or 6705. #8476 planned a supersession of 0030 and 0036 in #5254 and of 0027 and 0040 in #8345, and both merged as a record of another decision (ADR 0054 and ADR 0055), so neither supersedes these records. This change therefore sets `status: accepted` and `body-hash` on the three records, as #8227 did for ADR 0046. ADR 0041 keeps its active folder, and if its change archives first, its pull request sets `status: accepted` and `body-hash` on it (comment on #7497).
- A multi-line scan of `src/`, `tests/` and `.github/` with `\bADR(?:[ -]|[ \t]*\n[ \t]*(?:(?:#|//|\*|>)[ \t]*)?)?0*(?P<number>\d{1,4})\b` gives 5 wrapped citations on this base, and 2 of them cite a superseded record: `src/devops_cli/roadmap/status_sync.py:23` (ADR 0016) and `tests/invariants/test_hermetic_floor.py:232` (ADR 0007). The other 3 cite ADR 0049, ADR 0047 and ADR 0023, which are in force. After the two moves, 4 wrapped citations remain, and each cites a record in force.
- rumdl 0.3.11 (the pin of `pyproject.toml:124` and `.pre-commit-config.yaml:75`) with `enable = ["MD043"]` and the heading list of `design.md` gives: ADR 0056 and ADR 0051 to ADR 0054 pass; ADR 0055 fails with `Unexpected heading '## Status History' at position 9` until a trailing `*` follows `## More Information`; a record with `## Options` fails with `Expected heading '## Considered Options', but found '## Options'`; a record with `### Revisit Condition` between `### Consequences` and `### Confirmation` fails; a record with `## Leaving the Tool` and `## Status History` passes.
- The `rumdl-pre-commit` hook at `v0.3.11` runs a second hook with `alias: rumdl-adr-template`: `uv run pre-commit run rumdl-adr-template --files docs/adr/0056-tests-double-edges-and-ratchet-programs.md` passes, `uv run pre-commit run rumdl-check --files docs/adr/0010-openspec-is-the-spec-and-change-proposal-layer.md` skips both hooks, and `uv run pre-commit run rumdl-check --files docs/adr/README.md` passes `rumdl check` and skips `rumdl check (ADR template headings)`.

#8476 says that the exact README text and the exact Purpose lines are "in the record of this issue". This change adds no record, and `docs/adr/` holds no record of #8476 (`ls docs/adr/0*.md` ends at 0056, which names issue 5250). So `design.md` carries that text, and the tasks of this change use it.

## Existing Tool Considered
rumdl (`https://github.com/rvben/rumdl`, pinned at 0.3.11 in `pyproject.toml` and `.pre-commit-config.yaml`) covers the heading check: MD043 enforces a required heading list and order, `?` matches the title, `*` allows the extra headings of a tool record and the `Status History` section, and a renamed heading fails. The alternatives check of #8476 records the verdict `in-use` for it. markdownlint-cli2 MD043 is the same rule behind a second Node linter, so it adds a dependency and no rule.

No open tool joins the status of a record to an OpenSpec change folder: MADR 4.0.0 is a template, adr-tools has no status check, log4brains shows a status without a rule, the OpenSpec CLI reads only `openspec/`, and rumdl and markdownlint read one file at a time. The rule costs about 20 lines on the existing `CONST_OPENSPEC_CHANGE_NAME_RE` and 6 tests, about 0.15 M tokens and 1 hour to build, keep and fix. To keep costs about 0: the grammar is one constant.

The wrapped-citation scan costs one pattern, the line count and 1 test, about 0.05 M tokens and 20 minutes, and keeps the set of superseded numbers that the test already reads from the front matter. `ripgrep --multiline` matches the wrap but a script must still build that set, git grep reads one line, and Vale and ast-grep hold fixed patterns.

The internal code that this change deletes: the one-line scan loop of `_citations` in `tests/invariants/test_adr_superseded_citations.py`, which the match-offset count replaces.
