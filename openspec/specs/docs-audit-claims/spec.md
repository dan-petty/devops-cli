# docs-audit-claims Specification

## Purpose

Deterministic audit of documented commands, paths, and source identifiers across OpenSpec specs, accepted ADRs, READMEs, and guides during `docs-audit`.

## Requirements

### Requirement: Spec and ADR claim findings emit feat groups
`collect_claim_groups` SHALL report one `feat` group (`FindingCategory.MISSING_FUNCTIONALITY`) per OpenSpec spec (`openspec/specs/**/spec.md`) or accepted ADR (`docs/adr/[0-9]*.md` with `status: accepted`) that claims a missing `devops` command, path, or identifier, and SHALL report zero findings for valid claims or prose-only text. When `check_commands` is false, it SHALL report no `missing-command-claim` finding for a `devops` command span.

#### Scenario: Missing command in spec and missing identifier in accepted ADR
- **WHEN** an OpenSpec requirement names `devops foo bar` *(example)* or an accepted ADR names `MAX_RETRIES` absent from tracked sources
- **THEN** `run_docs_audit` emits one `feat` group naming the spec requirement or ADR line with build and delta/update fixes

### Requirement: Guide and README missing claims emit docs groups
`collect_claim_groups` SHALL report one `docs` group per README or guide whose code span names a missing path, unknown `devops` command, or identifier absent from tracked non-document source files, while dry-run performs zero requests or tool calls. When `check_commands` is false, it SHALL report no `missing-command-claim` finding for a `devops` command span.

#### Scenario: Guide missing path or identifier vs present source symbol
- **WHEN** `README.md` names missing `src/missing.py` or a guide names missing `MAX_RETRIES` alongside present `MAX_WORKERS` in `src/app.py`
- **THEN** `run_docs_audit` reports the missing path or identifier line as a `docs` group and reports zero findings for `MAX_WORKERS`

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
