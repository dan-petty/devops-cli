# Spec Delta

## MODIFIED Requirements

### Requirement: A failed check tool stops the docs audit

A check tool of the step that fails SHALL stop the run with a `ToolExecutionError` that names the tool, its exit code and the end of its output on one line, at most 300 characters, masked. A tool fails on an exit code that it does not use for findings, or on output that is not its JSON shape. The step SHALL give no finding and no clean audit for a failed tool.

#### Scenario: Each failure of a check tool

- **WHEN** a test runs the step on a clone of devops-cli where rumdl prints `{}`, rumdl prints no JSON, rumdl exits 2, Vale exits 2 with an indented JSON error on stderr, Vale prints no JSON, `docs check` exits 2 with "Connection refused", `docs check` exits 1 with output that is not JSON, `docs generate` exits 1, `docs generate` prints no JSON, or the drift probe exits 1 with an import error
- **THEN** each run raises `ToolExecutionError` that names the tool or the end of its output, and the error of Vale holds the `Text` field of its JSON error

### Requirement: Each defect line of docs check gives a finding

`devops docs check --format json` exits 1 with a document when it finds defects. The step SHALL give one finding for each defect record, group the findings by page in the check `stale-docs`, and go on with the other checks. The finding SHALL hold the record's path and line in its location, the record's rule, and the record's message in its text.

#### Scenario: A code-span path that is not in git and a stale page

- **WHEN** a test runs the step on a clone of devops-cli where the document holds a code-span path defect for `docs/TESTING.md` at line 295 and a stale page defect for `docs/CLI_REFERENCE.md`
- **THEN** the step gives a `stale-docs` group for `docs/CLI_REFERENCE.md` with the rule `stale-generated-doc`, and a `stale-docs` group for `docs/TESTING.md` with the title `fix the docs check defects of docs/TESTING.md` and the rule `code-span-path`

#### Scenario: A valid document with no defect

- **WHEN** a test gives the step a process that exits 1 and writes `{"version": 1, "defects": []}`
- **THEN** the step gives no finding and raises no error

## ADDED Requirements

### Requirement: The step reads the JSON document

The docs-audit step SHALL run `devops docs check --format json`, read stdout through `_tool_json`, and make each finding from one record. It SHALL NOT read a defect from stderr text.

#### Scenario: A warning on stderr makes no finding

- **WHEN** a test in `tests/roadmap/steps/test_roadmap_step_docs_audit.py` replaces the process call with a fake that returns exit code 1, a valid defect document on stdout and a Python warning line on stderr, then calls `_check_stale_docs`
- **THEN** the step returns only the findings of the document, and no finding text holds the absolute path of the test clone

### Requirement: A stale page finding holds the path from the root

Each finding SHALL hold the path from the root in `location` and SHALL hold the record's message in `text`.

#### Scenario: Stale generated page

- **WHEN** the fake document of the test in `tests/roadmap/steps/test_roadmap_step_docs_audit.py` holds a stale-page defect with the path `docs/commands/k8s.md`
- **THEN** the finding has the rule `stale-generated-doc`, the location `docs/commands/k8s.md`, and a text with no absolute path

### Requirement: The step accepts a key that it does not know

The step SHALL read a version 1 document that holds keys it does not know and SHALL keep its findings.

#### Scenario: An added key

- **WHEN** the fake document of the test in `tests/roadmap/steps/test_roadmap_step_docs_audit.py` holds an extra key `severity` in each defect
- **THEN** the step returns the same findings and raises no error

### Requirement: The step has no text parse of the docs check

The docs-audit step SHALL NOT parse a text line of `devops docs check`. It SHALL NOT read the summary line `MESSAGES.docs.check_failed`, SHALL NOT filter a line by the files of the clone, and SHALL NOT give the rule `docs-check`.

#### Scenario: The text parse is gone

- **WHEN** a test runs `git grep -n -e _STALE_PATTERNS -e _DOCS_CHECK_DEFECT -e _docs_check_defect -e _is_repository_page -e _DOCS_CHECK_RULE` on `src/devops_cli/roadmap/steps/docs_audit.py`
- **THEN** the search finds no line

## REMOVED Requirements

### Requirement: A defect line of docs check names a page of the clone

**Reason**: The step reads defect records from the JSON document, so it does not parse a text line and does not filter a line by the clone. A path from the root cannot be a host path or a path under `.venv`.

**Migration**: No action. The JSON document names each defect path from the root.
