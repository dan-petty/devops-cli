# Proposal: One generated block holds the quality limits (#4915)

## Why

Ten places in repository documents copy six quality limits by hand (`85`, `90`, `10`, `4`, `100`, `4,500`) without an automated check tying copies to their sources.

## What Changes

- Add `src/devops_cli/docs/quality_limits.py` reading the five `pyproject.toml` quality limits via `tomllib` and `CONST_AGENTS_MD_MAX_CHARS` from `src/devops_cli/config/constants.py`, rendering a `QUALITY_LIMITS` marker block with source keys and the no-copy rule.
- Sync `CONTRIBUTING.md` (`QUALITY_LIMITS`) in `DocGenerator.synced_blocks`, `write_all_docs`, and `check_docs`.
- Move the changed-line coverage floor to `[tool.diff_cover] fail_under = 90` in `pyproject.toml` and update `.github/workflows/ci.yml` to run `diff-cover` with `--config-file pyproject.toml`.
- Add `CONTRIBUTING\.md$` and `pyproject\.toml$` to `docs-check` in `.pre-commit-config.yaml`.
- Replace each copied quality limit in the documented files with a link to `CONTRIBUTING.md#quality-limits`.

## Capabilities

### Modified Capabilities
- `docs-ste-style`: Synchronized `QUALITY_LIMITS` block in `CONTRIBUTING.md` and link-only references across docs.
