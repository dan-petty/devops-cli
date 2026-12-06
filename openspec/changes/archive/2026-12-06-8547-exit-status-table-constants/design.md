# Design

## Decisions
- Introspect `devops_cli.config.constants` for `CONST_EXIT_*` integer constants, sort numerically, and render each row through `_EXIT_STATUS_MEANINGS`.
- Fail loudly in `_exit_status_rows()` (`KeyError`) and in `test_error_catalog_lists_every_exit_status_constant` whenever a `CONST_EXIT_*` constant has no documented meaning.

## Rejected alternatives
- Maintain a hand-written list of rows in `generate_error_catalog_docs`: rejected because new exit constants silently drift out of `docs/ERRORS.md`.
- Introduce `cogapp`: rejected by ADR 0025 in favor of the existing `DocGenerator`.
