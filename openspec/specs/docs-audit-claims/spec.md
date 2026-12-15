# docs-audit-claims Specification

## Purpose

Deterministic audit of documented commands and paths across OpenSpec specs, accepted ADRs, READMEs, and guides during `docs-audit`.

## Requirements

### Requirement: The claims check resolves command spans only when asked
When `check_commands` is false, `collect_claim_groups` SHALL report no `missing-command-claim` finding for a code span that starts with `devops` or `uv run devops`. When `check_commands` is true, it SHALL resolve such a span against the command tree of the running process.

#### Scenario: A clone that holds the CLI source
- **WHEN** a test builds a fake clone that holds `src/devops_cli` and a spec that names an option that the command tree does not hold, and it runs `collect_claim_groups` on the clone with `check_commands=False`
- **THEN** the result holds no `missing-command-claim` finding for that spec

#### Scenario: A clone without the CLI source
- **WHEN** a test builds a fake clone with no `src/devops_cli` and the same spec, and it runs `collect_claim_groups` on the clone with the default arguments
- **THEN** the result holds one `missing-command-claim` finding that names the option as unknown

### Requirement: Prose-only claims decision point
The decision point registry SHALL register `docs.prose_claim` with bands `continue`, `review`, and `flag`, start cuts holding 0 cases in `POINT_CUTS` and `FIT_BAR_POINTS`, and fit-bar enforcement refusing mode `on` until 30 labelled cases pass.

#### Scenario: Registry lookup and fit bar enforcement
- **WHEN** `docs.prose_claim` is looked up in `REGISTRY` and loaded in mode `on` with 0-case start cuts
- **THEN** the point exposes bands `continue`, `review`, and `flag` and settings validation refuses mode `on`

### Requirement: Weekly rotating prose-claim audit in docs-audit
`docs-audit` SHALL collect prose-only claims (holding no inline code spans) in path and line order, rotate a window of `roadmap.docs_audit.prose_claim_limit` claims each ISO week, send location, claim text, and code evidence to `docs.prose_claim`, add one `possible missing implementation` group only for band `flag` in mode `on`, record only in mode `shadow`, and make zero calls in mode `off` or `--dry-run`.

#### Scenario: Flag band in mode on versus shadow and off
- **WHEN** `docs-audit` runs on a prose-only claim with a stub `docs.prose_claim` returning `flag`
- **THEN** mode `on` emits one `possible missing implementation` group, mode `shadow` logs a decision record with zero groups, and mode `off` makes zero calls

### Requirement: Spec and ADR path and command claims emit feat groups
`collect_claim_groups` SHALL report one `feat` group (`FindingCategory.MISSING_FUNCTIONALITY`) per OpenSpec spec (`openspec/specs/**/spec.md`) or accepted ADR (`docs/adr/[0-9]*.md` with `status: accepted`) that claims a missing `devops` command or path, and SHALL report zero findings for valid claims or prose-only text. When `check_commands` is false, it SHALL report no `missing-command-claim` finding for a `devops` command span.

#### Scenario: Missing command in a spec and missing path in an accepted ADR
- **WHEN** an OpenSpec requirement names `devops foo bar` *(example)* or an accepted ADR names a path under a tracked top-level entry that the tree does not hold
- **THEN** `run_docs_audit` emits one `feat` group naming the spec requirement or ADR line with build and delta/update fixes

### Requirement: Guide and README path and command claims emit docs groups
`collect_claim_groups` SHALL report one `docs` group per README or guide whose code span names a missing path or unknown `devops` command, while dry-run performs zero requests or tool calls. When `check_commands` is false, it SHALL report no `missing-command-claim` finding for a `devops` command span.

#### Scenario: Guide missing path vs present tracked file
- **WHEN** a README names `src/missing.py` and `src/app.py`, while `src/app.py` is tracked
- **THEN** `run_docs_audit` reports the `src/missing.py` line as a `docs` group and reports zero findings for `src/app.py`

### Requirement: Path claims use the shared anchored check
`collect_claim_groups` SHALL report a `missing-path-claim` finding only when the shared docs path check reports the span as missing, anchored at a tracked top-level entry or a package directory. A path that starts at no tracked top-level entry or package directory, such as a path of another product, SHALL give no finding. A gitignored file under a tracked top-level entry is not in the tracked tree and SHALL give a finding.

#### Scenario: A file of another product gives no finding and a missing tracked path gives one
- **WHEN** the fixture spec holds `template/default.tmpl` and `ansible/playbooks/nope.yaml`, and the tracked tree holds `ansible/` and no top-level `template/`
- **THEN** `collect_claim_groups` returns no `missing-path-claim` finding for `template/default.tmpl` and one `missing-path-claim` finding for `ansible/playbooks/nope.yaml`

#### Scenario: A gitignored file follows the tracked tree
- **WHEN** a README names `.data/x.md`, `docs/a.md` and `docs/gen.md`, and `.gitignore` lists `.data/` and `docs/gen.md`, and `docs/a.md` is the only tracked file under `docs/`
- **THEN** `collect_claim_groups` returns one `missing-path-claim` finding, for `docs/gen.md`

### Requirement: The claims module uses the existing public path function
`src/devops_cli/roadmap/steps/docs_audit_claims.py` SHALL obtain each path defect from the public function `missing_path_for_span` in `src/devops_cli/docs/path_collector.py`, build its tree with `tracked_tree_from_files`, and SHALL NOT define `_looks_like_path` or `_path_exists`.

#### Scenario: The claims module holds no private path heuristic
- **WHEN** a test imports `devops_cli.roadmap.steps.docs_audit_claims` and reads its names
- **THEN** the name `missing_path_for_span` of the module is the object `devops_cli.docs.path_collector.missing_path_for_span`, and the module has no attribute `_looks_like_path` and no attribute `_path_exists`

### Requirement: The claims check reads no source symbol
The claims check SHALL NOT report a finding for the name of a source symbol, such as a constant, a function or a dotted name, and SHALL NOT read source files to find such names.

#### Scenario: A negation with a snake_case name gives no group
- **WHEN** an accepted ADR in the fixture holds a line that says the name `foo_bar` is gone, and it holds no other claim
- **THEN** `collect_claim_groups` returns no group for that ADR

### Requirement: Command claims skip a missing required parameter
When `check_commands` is true, `collect_claim_groups` SHALL report a command claim only for the defects `UNKNOWN_COMMAND`, `UNKNOWN_OPTION`, `INVALID_CHOICE` and `UNEXPECTED_ARGUMENT`, and SHALL NOT report `MISSING_REQUIRED`. The resolver SHALL keep `MISSING_REQUIRED` for its other callers.

#### Scenario: A real flag gives no finding and an unknown subcommand gives one
- **WHEN** the fixture ADR holds the span `devops gh api --paginate` *(example)* and the span `devops nosuchcommand` *(example)*
- **THEN** `collect_claim_groups` with the default `check_commands` returns no `missing-command-claim` finding for the page read and one `missing-command-claim` finding for the unknown subcommand

### Requirement: The claims group title uses a neutral verb
The claims check SHALL give each group the title `fix missing claim in <path>`.

#### Scenario: A spec group title starts with the neutral verb
- **WHEN** the clone holds `openspec/specs/docs-audit-claims/spec.md` with one path claim that the shared check rejects
- **THEN** the group title is `fix missing claim in openspec/specs/docs-audit-claims/spec.md`

### Requirement: Path claims skip negative clauses, spec scenarios, globs, cross-repo paths, and frozen ADRs
`collect_claim_groups` SHALL skip `missing-path-claim` findings for frozen accepted ADRs (`docs/adr/NNNN-*.md`), glob patterns containing `*` or `?`, lines inside OpenSpec `#### Scenario:` blocks, paths governed by negative or absence clauses (such as `SHALL NOT`, `MUST NOT`, `is deleted`, `does not exist`, or `no longer`), and paths explicitly qualified as belonging to another repository, caller repository, or upstream reference.

#### Scenario: Non-actionable path claims produce zero findings while normative claims still report
- **WHEN** a repository holds a spec with a negative deletion requirement, a glob pattern, a normative missing path, and a synthetic scenario fixture path, plus a README with cross-repo references and a local missing path, plus an accepted ADR with a historical missing path
- **THEN** `collect_claim_groups` reports only the normative missing path in the spec and the local missing path in the README
