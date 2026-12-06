## ADDED Requirements

### Requirement: Exit status table lists every exit constant
`devops docs generate` SHALL build the Standard Process Exit Codes table of `docs/ERRORS.md` from one mapping over every `CONST_EXIT_*` constant in `devops_cli.config.constants`, sorted numerically, and SHALL describe `CONST_EXIT_TEMPFAIL` (`75`) as a temporary failure where a retry can succeed later.

#### Scenario: Every exit constant has a row
- **WHEN** `DocGenerator.generate_error_catalog_docs()` renders `## Standard Process Exit Codes`
- **THEN** the table has a row for each `CONST_EXIT_*` constant (`0`, `1`, `2`, `10`, `75`, `127`, `130`), `75` names `CONST_EXIT_TEMPFAIL` with retry guidance, and a missing constant fails the test
