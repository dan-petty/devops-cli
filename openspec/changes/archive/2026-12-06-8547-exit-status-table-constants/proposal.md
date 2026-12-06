# Proposal: #8547

## Why
`DocGenerator.generate_error_catalog_docs` hard-codes only four rows (`0`, `1`, `2`, `130`) in `## Standard Process Exit Codes` of `docs/ERRORS.md`, omitting `CONST_EXIT_ERROR_INFERENCE` (`10`), `CONST_EXIT_TEMPFAIL` (`75`), and `CONST_EXIT_COMMAND_NOT_FOUND` (`127`).

## What Changes
- Map every `CONST_EXIT_*` integer constant in `devops_cli.config.constants` to its meaning via `_EXIT_STATUS_MEANINGS` and `_exit_status_rows()` in `src/devops_cli/docs/generator.py`.
- Add `test_error_catalog_lists_every_exit_status_constant` in `tests/docs/test_docs.py` failing on missing constants and checking the `75` retry text.
- Regenerate `docs/ERRORS.md` via `uv run devops docs generate` and update `openspec/specs/docs-error-catalog/spec.md`.

## Capabilities
- `docs-error-catalog`: dynamically generate `## Standard Process Exit Codes` from `CONST_EXIT_*` constants.

## Impact
Readers see every CLI process exit code including `75` (`CONST_EXIT_TEMPFAIL`), and any future `CONST_EXIT_*` constant without a documented row fails the docs test.

## Feasibility
Confirmed against `src/devops_cli/config/constants.py` (7 `CONST_EXIT_*` integer constants) and `docs/ERRORS.md` (`0, 1, 2, 130`).

## Existing Tool Considered
Reuses the repository's existing `DocGenerator` (`src/devops_cli/docs/generator.py`); `cogapp` was rejected by ADR 0025 (`alternatives` check verdict: `rejected`).
