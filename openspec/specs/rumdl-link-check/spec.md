# rumdl-link-check Specification

## Purpose

Check relative links and heading anchors across hand-written, prompt, generated, and tool-generated Markdown files using `rumdl` (`MD051` and `MD057`) at commit time with the hook `rumdl-check`.

## Requirements

### Requirement: Pre-commit hook and runner tool pin rumdl
`.pre-commit-config.yaml` SHALL configure `rvben/rumdl-pre-commit` (`id: rumdl-check`) on Markdown files and `RUNNER_TOOLS` SHALL declare `rumdl` with `hook:rumdl-check` and `job:docs-audit`. The devtools image SHALL give `rumdl` to the runner image, because the docs-audit step runs in that image with no setup of a checkout (#8889).

#### Scenario: Runner tool table holds rumdl for hook:rumdl-check
- **WHEN** `RUNNER_TOOLS` is inspected
- **THEN** `rumdl` is registered with source `ToolSource.DEVTOOLS`, and its `needed_by` holds `"hook:rumdl-check"` and `"job:docs-audit"`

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
