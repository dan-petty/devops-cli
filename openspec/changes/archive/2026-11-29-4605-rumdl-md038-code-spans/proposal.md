# Proposal: #4605

## Why
CommonMark ends a code span at the first matching backtick run, so nested backticks split a span and can leave an edge space that hides rendering errors. `.rumdl.toml` currently enables only `MD051` and `MD057`, and `tests/gate/rumdl_links.py` skips `openspec/specs/`. Enabling `MD038`, extending `in_scope_documents` to `openspec/specs/`, fixing the existing edge-space and split spans, and moving log-prefix trailing-space notes into prose prevents broken code spans on `main`. Closes #4605.

## What Changes
- Enable `MD038` alongside `MD051` and `MD057` in `.rumdl.toml`.
- Update `_EXPECTED_RULES`, `check_rumdl_reports_each_defect`, and `in_scope_documents` in `tests/gate/rumdl_links.py` so `MD038` is verified by a planted defect and `openspec/specs/` Markdown files are checked.
- Fix split nested-backtick spans in `openspec/specs/roadmap-stage/trace-gate/spec.md` and `openspec/specs/cluster-secrets-loader/spec.md`, move deliberate trailing-space log prefix notes into prose in `docs/roadmap/stage.md`, and clean all `MD038` findings across in-scope documents.
- Update `CONTRIBUTING.md`, `docs/SDLC.md`, and `docs/TESTING.md` to name `MD038` and `openspec/specs`, and add invariant tests in `tests/invariants/test_rumdl_links.py`.

## Capabilities
- `rumdl-link-check` (modified): enable `MD038`, extend `in_scope_documents` to tracked `openspec/specs/`, and enforce clean code spans without padded log prefixes.

## Impact
- Commits and `devops ci --check --only docs` fail whenever a Markdown file in scope introduces an unnecessary edge space or split code span caught by `MD038`.
- Rollback: `git revert`.

## Feasibility
- Confirmed `.rumdl.toml` enables only `["MD051", "MD057"]`, `tests/gate/rumdl_links.py:31,115` excludes `MD038` and `openspec/specs/`, `docs/roadmap/stage.md:181` contains padded prefix spans, and `rumdl check --enable MD038,MD051,MD057` reports 45 findings across 23 files on `origin/main`.

## Existing Tool Considered
- Uses `rvben/rumdl` (`rumdl==0.3.8`, already pinned in `pyproject.toml`) with rule `MD038` enabled in `.rumdl.toml`, writing no custom Markdown code-span linter.
