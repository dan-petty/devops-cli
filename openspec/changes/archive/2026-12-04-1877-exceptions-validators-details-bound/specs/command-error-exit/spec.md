## ADDED Requirements

### Requirement: Details bound in the base exception
`DevOpsCLIError` SHALL limit each string value of `details` (top-level and nested) to `CONST_MAX_ERROR_DETAIL_LENGTH` characters after it masks secrets.

#### Scenario: A long detail is cut in the constructor
- **WHEN** a test constructs `DevOpsCLIError` with a top-level `details` value and a nested `details` value of 257 characters
- **THEN** each stored string value in `details` has length `CONST_MAX_ERROR_DETAIL_LENGTH` (256)

### Requirement: Manual detail slices are removed
A call site in `src/` SHALL NOT truncate a value that it passes into `details` with a `[:256]` or `[:CONST_MAX_ERROR_DETAIL_LENGTH]` slice.

#### Scenario: No manual detail slices remain in src
- **WHEN** a test scans every `details` keyword argument in `src/` with `ast`
- **THEN** it reports zero `[:256]` or `[:CONST_MAX_ERROR_DETAIL_LENGTH]` slices

### Requirement: CLI boundary reports an unexpected exception
The CLI entry point SHALL map an exception that is not a `DevOpsCLIError`, `typer.Exit`, or `typer.TyperException` to exit code `CONST_EXIT_FAILURE` and error code `UNEXPECTED_ERROR` (`UnexpectedError`).

#### Scenario: A ValueError at the CLI boundary
- **WHEN** a command invoked through the CLI entry point raises an unexpected `ValueError`
- **THEN** the CLI exits with `CONST_EXIT_FAILURE` and prints `UNEXPECTED_ERROR` without a traceback on stdout

### Requirement: Bare built-in raises outside validators are prohibited by ast-grep
The rule `.ast-grep/rules/no-bare-builtin-raise.yml` SHALL fail on bare `ValueError`, `RuntimeError`, and `TypeError` raises in `src/` outside Pydantic `@*validator` functions, and SHALL report 0 findings on `src/`.

#### Scenario: The ast-grep rule scan and tests pass
- **WHEN** `ast-grep scan` runs on `src/` and `ast-grep test` runs on `.ast-grep/rule-tests/`
- **THEN** both exit 0 with zero findings
