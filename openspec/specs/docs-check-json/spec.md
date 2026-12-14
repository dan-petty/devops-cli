# docs-check-json Specification

## Purpose

Give `devops docs check` a machine-readable defect document so that a caller reads each defect's path, line, rule and message without parsing human text.

## Requirements

### Requirement: The check writes a JSON document on request

`devops docs check` SHALL take `--format text|json`, default `text`. With `--format json`, it SHALL write one JSON document to stdout, SHALL write no human defect line, and SHALL exit 0 with no defect and 1 with defects.

#### Scenario: A stale page and a code-span path defect

- **WHEN** a test in `tests/docs/test_docs_check_json.py` runs `devops docs check --format json` on a tree with a stale page and a code-span path defect
- **THEN** stdout parses as JSON with `version` 1 and 2 defects, each `path` is relative to the tree root, and the exit code is 1

#### Scenario: A clean tree

- **WHEN** a test in `tests/docs/test_docs_check_json.py` runs `devops docs check --format json` on a tree with no defect
- **THEN** stdout parses as the document `{"version": 1, "defects": []}` and the exit code is 0

### Requirement: A defect record holds the path from the root

Each collector and `DocGenerator.check_docs` SHALL make a defect record with `path` relative to the repository root, `line` or `null`, `rule`, and `message`.

#### Scenario: A collector gives a path from the root

- **WHEN** a test in `tests/docs/test_docs_defects.py` calls the path collector on a file under the root of the test repository
- **THEN** the record `path` is relative to the root, and it holds no absolute part of the test root

### Requirement: A stale page and an index defect use the path from the root

A stale page, a missing page and a missing index link SHALL give a record with `line` `null` and a `path` relative to the repository root.

#### Scenario: A stale page

- **WHEN** a test runs `devops docs check --format json` on a tree whose `docs/commands/k8s.md` is stale
- **THEN** the defect has `path` `docs/commands/k8s.md`, `line` `null`, rule `stale-generated-doc`, and a `message` that holds `docs/commands/k8s.md` and no absolute path

### Requirement: The text output keeps its wording

`devops docs check` and `devops docs generate --check` SHALL make their text output from the defect records, with the wording and line form that it has now, and SHALL name the path from the root.

#### Scenario: The text output keeps its line

- **WHEN** a test in `tests/docs/test_docs_check_json.py` runs `devops docs check` with no `--format` on a tree with a stale page
- **THEN** stderr holds one `Out-of-date documentation file:` line for the stale page, and the exit code is 1

#### Scenario: The generate check keeps its line

- **WHEN** a test in `tests/docs/test_docs.py` runs `devops docs generate --check` on a tree with a stale page
- **THEN** the output holds one `Out-of-date documentation file:` line for the stale page, holds no `DocDefect(` text, and the exit code is 1

### Requirement: The rule names are stable

The document SHALL name the check of each defect with one rule: `code-span-path`, `unknown-env-var`, `unknown-setting-key`, `unknown-option`, `stale-issue-cue`, `unresolved-argv`, `schedule-row`, `stale-generated-doc`, `missing-generated-doc`, or `missing-index-link`.

#### Scenario: A code-span path defect

- **WHEN** a test runs `devops docs check --format json` on a tree with a code-span path that is not in git
- **THEN** the defect has rule `code-span-path`, and its `line` is the line of the span

### Requirement: The document holds a version

The JSON document SHALL hold `version` 1, so a later change adds keys and a reader of this version still reads the document.

#### Scenario: The version key

- **WHEN** a test runs `devops docs check --format json` on a tree with a defect
- **THEN** the document holds `version` 1 and a `defects` list
