# rumdl-link-check Specification

## Purpose

Check relative links and heading anchors across hand-written, prompt, generated, and tool-generated Markdown files using `rumdl` (`MD051` and `MD057`) at commit time and in the `docs` CI gate row.

## Requirements

### Requirement: Pre-commit hook and runner tool pin rumdl
`.pre-commit-config.yaml` SHALL configure `rvben/rumdl-pre-commit` (`id: rumdl-check`) on Markdown files and `RUNNER_TOOLS` SHALL declare `rumdl` with `ci:docs`.

#### Scenario: Runner tool table holds rumdl for ci:docs
- **WHEN** `RUNNER_TOOLS` is inspected
- **THEN** `rumdl` is registered with source `ToolSource.CHECKOUT` and `"ci:docs"` in `needed_by`

### Requirement: Custom broken-links helper is removed
`_broken_links` and its three standalone link tests SHALL be removed from `tests/invariants/test_agents_md.py`.

#### Scenario: Broken-links helper is absent
- **WHEN** `tests/` and `src/` are searched for `_broken_links`
- **THEN** no references exist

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
