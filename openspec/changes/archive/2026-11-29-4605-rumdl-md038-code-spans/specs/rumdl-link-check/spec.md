## Purpose

Extends `rumdl-link-check` with `MD038` (`no-space-in-code`) across the four documentation classes and tracked living specifications in `openspec/specs/`.

## REMOVED Requirements

### Requirement: Root rumdl configuration enables only MD051 and MD057
**Reason**: Superseded by enabling `MD038` alongside `MD051` and `MD057`.

### Requirement: The docs row runs rumdl_links over the four document classes
**Reason**: Superseded by extending `in_scope_documents` to tracked living specifications under `openspec/specs/`.

## ADDED Requirements

### Requirement: Root rumdl configuration enables MD038, MD051, and MD057
The root `.rumdl.toml` SHALL enable `MD038`, `MD051`, and `MD057` in `[global] enable` and no other rules.

#### Scenario: Planted defects check verifies MD038, MD051, and MD057 only
- **WHEN** `check_rumdl_reports_each_defect()` runs `rumdl check` on a temporary directory containing a copy of `.rumdl.toml`, a padded code span, a dead relative link, a missing cross-file fragment, a missing same-file anchor, and a long line
- **THEN** `rumdl` exits non-zero and reports `MD038`, `MD051`, and `MD057` and no other rule

### Requirement: The docs row runs rumdl_links over the four document classes and living specs
The `docs` row of `devops ci` (`tests/gate/rumdl_links.py`) SHALL run `rumdl check` over the union of the `hand-written`, `prompt`, `generated`, and `tool-generated` Markdown classes and tracked Markdown paths under `openspec/specs/`, excluding `CHANGELOG.md` and `openspec/changes/`.

#### Scenario: In-scope documents pass rumdl check
- **WHEN** `uv run devops ci --check --only docs` executes
- **THEN** the `docs` row runs `rumdl_links` over `in_scope_documents(REPO_ROOT)` and exits 0 with no findings

### Requirement: Deliberate trailing space of a log prefix moves into prose
Each code span of `docs/roadmap/stage.md` naming a log prefix MUST hold no edge space, and the text immediately following it MUST state `ends with a space`.

#### Scenario: Stage page holds trimmed prefix tokens and trailing-space prose
- **WHEN** `tests/invariants/test_rumdl_links.py` parses `docs/roadmap/stage.md` with `MarkdownIt().parse` and inspects `code_inline` tokens whose stripped content is `decision` or `decision outcome`
- **THEN** each token matches its stripped content and the following `text` token includes `ends with a space`

### Requirement: Repository docs name MD038 and openspec/specs
`CONTRIBUTING.md`, `docs/SDLC.md`, and `docs/TESTING.md` MUST name `MD038` alongside `MD051` and `MD057` and MUST name `openspec/specs` as part of the `docs` row scope.

#### Scenario: Documentation references are present
- **WHEN** `tests/invariants/test_rumdl_links.py` reads `CONTRIBUTING.md`, `docs/SDLC.md`, and `docs/TESTING.md`
- **THEN** each document contains both `MD038` and `openspec/specs`
