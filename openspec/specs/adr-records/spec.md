# adr-records Specification

## Purpose
The rules of the decision records that the repository checks: a proposed record names the active OpenSpec change of its issue, and code, tests and workflows cite the record in force, also across a line break.

## Requirements

### Requirement: Code, tests and workflows cite the record in force
A test SHALL read each `docs/adr/*.md` front matter and SHALL fail on a superseded `ADR <number>` citation (including line-wrapped citations) across `src/`, `tests/`, `.github/`, `k8s/devops`, `k8s/README.md`, `docs/`, `openspec/specs/`, root `*.md`, and `.agents/skills` (`.py`, `.md`, `.yml`, `.yaml`, `.conf`), except per-`(path, record)` history exceptions. Archived changes, `CHANGELOG.md`, and `docs/adr/` stay excluded.

#### Scenario: A citation of a superseded record
- **WHEN** a source file cites `ADR 0003`, which is superseded
- **THEN** the test fails and names the file and the line

#### Scenario: A citation that wraps after ADR
- **WHEN** a file holds `(ADR` at the end of a line and `# 0016)` at the start of the next one, and ADR 0016 is superseded
- **THEN** the test fails and names the line of `ADR`

#### Scenario: A wrapped citation of a record in force
- **WHEN** a file holds a citation that wraps after `ADR`, and that record is in force
- **THEN** the test passes

#### Scenario: The history
- **WHEN** a file under `openspec/changes/archive/`, `CHANGELOG.md` or `docs/adr/` cites a superseded record
- **THEN** the test passes

#### Scenario: A citation of a record in force
- **WHEN** a file cites `ADR 0047`
- **THEN** the test passes

#### Scenario: Widened roots and `.conf` files are scanned
- **WHEN** `tests/invariants/test_adr_superseded_citations.py` collects scanned paths
- **THEN** it includes `k8s/devops`, `docs` (outside `docs/adr`), `.agents/skills`, `k8s/README.md`, root `*.md`, and `.conf` files, and respects per-`(path, record)` history exceptions

#### Scenario: A living spec is scanned
- **WHEN** `tests/invariants/test_adr_superseded_citations.py` collects scanned paths
- **THEN** it includes `openspec/specs/decision-steps/spec.md`

#### Scenario: A superseded citation in a living spec
- **WHEN** a file under `openspec/specs/` cites `ADR 0019`, which is superseded, and the exception list holds no key for that file and that record
- **THEN** the test fails and names the file and the line

#### Scenario: A history exception of a living spec
- **WHEN** a file under `openspec/specs/` cites a superseded record as a scenario input or as a past event, and the exception list names that file, that record and a reason
- **THEN** the test passes. The exception holds no line number, and the test fails when the exception names a file that does not exist, a record that the file does not cite, or an empty reason

### Requirement: ADR records the five owner decisions with dates, limits, and stable anchors

`docs/adr/0038-owner-decisions-on-what-agents-may-do.md` SHALL use MADR 4 format (`status: accepted`, `decision-makers: [owner]`, `issue: 4787`, matching `body-hash`), list Decisions 1 through 5 under `### Decision 1` through `### Decision 5` headings inside `## Decision Outcome` with each decision's date and limit, and reference the `'Only a person'` paragraph of `AGENTS.md` without copying its list.

#### Scenario: ADR invariants and index validate

- **WHEN** `uv run pytest -n 4 tests/invariants/test_adr_records.py` and `uv run devops docs check` run
- **THEN** both exit 0 and `docs/adr/README.md` indexes ADR `0038`

### Requirement: k8s README states Decision 1

The `Agent sessions` section of `k8s/README.md` SHALL state that agents apply manifests, restart workloads, and exercise workloads in the lab cluster, and SHALL describe `agents/` of the environment tree as one read-only identity rather than the limit of agent access.

#### Scenario: Agent sessions section agrees with ADR 0038 Decision 1

- **WHEN** a reader opens the `Agent sessions` section of `k8s/README.md`
- **THEN** it states the three permitted lab-cluster actions and does not present read-only access as the overall limit

### Requirement: The pin policy ADR amends ADR 0013
The change SHALL record in `docs/adr/` an accepted ADR amending ADR `0013` (`issue: 5135`, `tracker: 5120`, `amends: ["0013"]`) stating that all four refs track `main` until the cutover (`#5134`), one Renovate group in `dan-petty/homelab` pins the devops `targetRevision`, prometheus `values` ref, dashboards ref, and image tags to one release tag after the cutover (`#6582`), and Image Updater keeps its `argocd` digest write-back with no `writeBackConfig`.

#### Scenario: ADR invariants and index pass
- **WHEN** `uv run pytest -n 4 tests/invariants/test_adr_records.py` and `uv run devops docs check` run
- **THEN** both pass with ADR `0013`'s `body-hash` unchanged, `amended-by` naming the new record, one dated `Status History` line added to ADR `0013`, and the new record listed in `docs/adr/README.md`

### Requirement: Roadmap state record consolidates ADR 0001 and ADR 0016

`docs/adr/0042-issues-labels-and-body-records-hold-roadmap-state.md` SHALL supersede `0001` and `0016` in MADR 4 form within 1,000 body words, 10 title words, 60 slug characters, and the freed alternatives entry-token budget, restating the never-revert rule, the 2026-10-23 planner deletion, owner decision D4 (`#5482`), single-PATCH label writes with ADR `0021` rules 2-4, and deferred issue types/fields pending `#6160`.

#### Scenario: Consolidated ADR validates with bidirectional supersession and citation checks

- **WHEN** `tests/invariants/test_adr_records.py`, `tests/invariants/test_adr_superseded_citations.py`, `tests/roadmap/test_roadmap_adr.py`, and `uv run devops docs check` run
- **THEN** all checks exit 0, `docs/adr/README.md` lists ADR `0042` superseding `0001` and `0016`, both superseded records carry `status: superseded` and `superseded-by: ["0042"]`, and zero active source or test citations reference ADR `0001`, ADR `0002`, or ADR `0016`

### Requirement: Decision-model record consolidates ADR 0019 and ADR 0020

`docs/adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md` SHALL supersede `0019` and `0020` in MADR 4 form within length and alternatives-budget limits, restating rules 1-7 (`Jev is never the security boundary`, `prior cut in shadow`, `fail back to the current behavior`, hashed logs, `bars are written before the data`) and linking `docs/roadmap/decision-points.md`.

#### Scenario: Consolidated decision-model ADR validates with catalogue and citation checks

- **WHEN** `tests/invariants/test_adr_records.py`, `tests/invariants/test_adr_superseded_citations.py`, `tests/roadmap/test_roadmap_decision_table.py`, `tests/roadmap/test_roadmap_alternatives.py`, and `uv run devops docs check` run
- **THEN** all exit 0, `docs/roadmap/decision-points.md` holds every registered point with its bar, no `src/devops_cli/roadmap/` module defines a registered-point cut constant, and zero active source, test, or workflow files cite ADR 0019 or ADR 0020

### Requirement: Guard moved or deleted paths named by accepted ADRs

The `adr-path-history` pre-commit hook (`pre-commit` and `manual` stages) SHALL fail when a change moves or deletes a code-span path present at the base revision in an accepted ADR body without adding a line under `## Status History`, SHALL read all ADR blobs for a revision in a single `git cat-file --batch` subprocess rather than one `git show` per ADR, and `docs/adr/README.md` SHALL name `adr-path-history` at that rule.

#### Scenario: Rename or deletion without Status History fails while added Status History or pre-existing missing path passes

- **WHEN** a change renames or deletes a code-span path named in an accepted ADR body
- **THEN** `adr-path-history` exits `1` naming the ADR and path if no line is added under `## Status History`, exits `0` when a line is added under `## Status History`, and exits `0` for paths absent at the base revision or non-accepted records

#### Scenario: Commit range comparisons and README reference validate

- **WHEN** `adr-path-history` runs with `--base` or `GITHUB_BASE_REF`, or `tests/invariants/test_adr_records.py` runs
- **THEN** commit ranges are compared against `HEAD`, and `docs/adr/README.md` names `adr-path-history` at the `## Status History` rule

#### Scenario: Revision ADR reads use one batch Git subprocess

- **WHEN** `adr_path_history_problems` reads multiple ADR files at a revision
- **THEN** it invokes `git cat-file --batch` once per revision instead of one `git show` per ADR file

### Requirement: A proposed record names the active change of its issue
The check of `docs/adr/` SHALL report a record with `status: proposed` when its front matter names no `issue`, or when that issue has no active change folder. A record of another status SHALL pass this rule. `record_problems` SHALL require the keyword `active_issues` and SHALL send no request.

#### Scenario: A proposed record with no active change
- **WHEN** `record_problems` reads a record with `status: proposed` and `issue: 4`, and `active_issues=frozenset()`
- **THEN** it returns one problem that names the file and issue 4

#### Scenario: A proposed record with its active change
- **WHEN** `record_problems` reads the same record with `active_issues=frozenset({4})`
- **THEN** it returns no problem for the active-change rule

#### Scenario: A proposed record with no issue
- **WHEN** `record_problems` reads a record with `status: proposed` and no `issue`, and `active_issues=frozenset()`
- **THEN** it returns one problem that names the file and the missing issue

#### Scenario: Two proposed records with different issues
- **WHEN** `record_problems` reads a record with `issue: 4` and a record with `issue: 5`, and `active_issues=frozenset({4})`
- **THEN** it returns a problem for the record with issue 5 only

#### Scenario: An accepted record needs no active change
- **WHEN** `record_problems` reads a record with `status: accepted` and `issue: 5`, and `active_issues=frozenset()`
- **THEN** it returns no problem for the active-change rule

#### Scenario: The active change folders of a checkout
- **WHEN** `active_change_issues(root)` runs on a root that holds the folders `openspec/changes/12-a/` and `openspec/changes/archive/2026-01-01-13-b/` and the file `openspec/changes/14-c.md`
- **THEN** it reads each folder whose name fullmatches `CONST_OPENSPEC_CHANGE_NAME_RE`, and returns `frozenset({12})`

#### Scenario: A caller omits the active issues
- **WHEN** a caller runs `record_problems(texts)` with no `active_issues`
- **THEN** the call raises `TypeError`

#### Scenario: The records of the repository
- **WHEN** `uv run pytest -n 0 tests/invariants/test_adr_records.py` runs
- **THEN** the test passes `active_issues=active_change_issues(REPO_ROOT)`, and every record with `status: proposed` names an issue with an active change folder

### Requirement: The strict front matter refuses the forms of another repository
`AdrFrontMatter` SHALL refuse a key that it does not define, a `status` value that `AdrStatus` does not hold, a `decision-makers` value that is not a list, and a `date` that is not a full ISO date. `adr_of` SHALL raise `ValidationError` that names the file, and the invariant test SHALL report each record of `docs/adr/` that holds one of the forms.

#### Scenario: The seven forms of a MADR 4 record
- **WHEN** `AdrFrontMatter.model_validate` reads `decision-makers: Ann, Bob`, a key `tags`, `status: Accepted`, `date: 2025-01`, `status: superseded by ADR-0005`, the keys `parent` and `nav_order`, and `status: draft`
- **THEN** each raises `ValidationError`, and `uv run pytest -n 4 tests/roadmap/test_roadmap_adr.py` exits 0

#### Scenario: A record of this repository that holds a form
- **WHEN** `record_problems` reads a record of `docs/adr/` whose front matter holds `status: Accepted`
- **THEN** it gives a problem line that names the file, and `uv run pytest -n 4 tests/invariants/test_adr_records.py` exits 0

### Requirement: Each decision record has a unique number
`record_problems` SHALL count the files of each 4-digit record number with `collections.Counter` and SHALL report a problem line naming each conflicting file whenever two or more records share a number, so the invariant test refuses duplicate ADR numbers.

#### Scenario: Two records with the same number
- **WHEN** `record_problems` reads `0001-a.md` and `0001-b.md` sharing ADR number `0001`
- **THEN** it returns a problem line that names both `0001-a.md` and `0001-b.md` and `tests/docs/test_docs_adr_records.py` and `tests/invariants/test_adr_records.py` pass

### Requirement: The path history hook loads only what it needs
The module `devops_cli.docs.adr_path_history` SHALL NOT load `devops_cli.docs.generator` or `devops_cli.main` when Python imports it, SHALL NOT load `devops_cli.docs.path_collector`, `devops_cli.config.settings` or `devops_cli.roadmap.adr` at that import, and SHALL NOT load the path collector or the ADR reader when the change deletes no path, so that the hook ends inside its limit of 10 s on a busy host.

#### Scenario: Import the hook module in a fresh interpreter
- **WHEN** a test imports `devops_cli.docs.adr_path_history` in a fresh interpreter and lists the loaded modules
- **THEN** none of `devops_cli.docs.generator`, `devops_cli.main`, `devops_cli.docs.path_collector`, `devops_cli.config.settings` and `devops_cli.roadmap.adr` is loaded

#### Scenario: A commit deletes no path
- **WHEN** a test runs `adr_path_history_problems` on a repository with a staged edit and no deletion, in a fresh interpreter
- **THEN** it returns an empty list, and neither `devops_cli.docs.path_collector` nor `devops_cli.roadmap.adr` is loaded

#### Scenario: The docs package keeps its names
- **WHEN** a test reads each name of `devops_cli.docs.__all__` from the package
- **THEN** each equals the same name of `devops_cli.docs.generator`, and an unknown name raises `AttributeError`

### Requirement: ADR batch git blob reads slice raw bytes
`devops_cli.docs.adr_path_history._read_many_at` SHALL read `git cat-file --batch` stdout as raw bytes (`text=False`) before slicing by header byte length so CRLF line endings and non-UTF-8 bytes do not shift offsets of later blobs.

#### Scenario: Batch read with CRLF and non-UTF-8 blobs
- **WHEN** `_read_many_at` reads a CRLF blob, a non-UTF-8 blob, and a trailing UTF-8 blob in one batch
- **THEN** each blob decodes cleanly at its exact byte boundary and the trailing blob keeps its full content
