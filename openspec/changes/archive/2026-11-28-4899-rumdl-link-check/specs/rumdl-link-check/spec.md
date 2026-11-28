# Specification: rumdl-link-check

## Purpose
Check relative links and heading anchors across hand-written, prompt, generated, and tool-generated Markdown files using `rumdl` (`MD051` and `MD057`) at commit time and in the `docs` CI gate row.

## ADDED Requirements

### Requirement: Root rumdl configuration enables only MD051 and MD057
The root `.rumdl.toml` SHALL enable `MD051` and `MD057` in `[global] enable` and no other rules.

#### Scenario: Planted defects check verifies MD051 and MD057 only
- **WHEN** `check_rumdl_reports_each_defect()` runs `rumdl check` on a temporary directory containing a copy of `.rumdl.toml`, a dead relative link, a missing cross-file fragment, a missing same-file anchor, and a long line
- **THEN** `rumdl` exits non-zero and reports `MD051` and `MD057` and no other rule

### Requirement: The docs row runs rumdl_links over the four document classes
The `docs` row of `devops ci` (`tests/gate/rumdl_links.py`) SHALL run `rumdl check` over the `hand-written`, `prompt`, `generated`, and `tool-generated` Markdown classes returned by `in_scope_documents`.

#### Scenario: In-scope documents pass rumdl check
- **WHEN** `uv run devops ci --check --only docs` executes
- **THEN** the `docs` row runs `rumdl_links` over `in_scope_documents(REPO_ROOT)` and exits 0 with no findings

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
