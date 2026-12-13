# Tasks: #9546

## 1. The defect record and the JSON document (behavior)

- [ ] 1.1 Add the failing tests: `tests/docs/test_docs_defects.py` checks that a collector record has a path from the root and no absolute part of the test root; `tests/docs/test_docs_check_json.py` checks the stale-page and code-span document, the clean document, and the text line.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs_defects.py tests/docs/test_docs_check_json.py`
- [ ] 1.2 Add `src/devops_cli/docs/defects.py` with `DocDefect` (`path`, `line`, `rule`, `message`), `DocsCheckDocument` (`version`, `defects`) and the rule names.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs_defects.py`
- [ ] 1.3 Change `path_collector.py`, `stale_issue.py`, `source_argv_collector.py` and `markdown_argv_collector.py` to return `DocDefect` records, add `describe_unresolved_defects` for `check_source_argv` and `check_documented_argv`, and keep `describe_unresolved_references` for `docs_audit_claims.py`.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs_path_collector.py tests/docs/test_docs_stale_issue.py tests/docs/test_docs_source_argv_collector.py tests/docs/test_docs_knowledge_base_argv.py`
- [ ] 1.4 Change `DocGenerator.check_docs` to return `tuple[bool, list[DocDefect]]` and to build the stale-page, missing-page and missing-index records with the path from the root and no line.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs.py tests/docs/test_docs_synced_blocks.py tests/docs/test_docs_job_result_bounds.py`
- [ ] 1.5 Add `--format text|json` to `devops docs check` (`src/devops_cli/commands/docs.py:164`) with `DocsCheckFormat`, write the JSON document to stdout, keep the text lines from the records, and add `HELP.docs.check_format`.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs_check_json.py tests/docs/test_docs.py`
- [ ] 1.5a Change `devops docs generate --check` (`src/devops_cli/commands/docs.py:124`, the second caller of `check_docs`) to print the `message` of each record with `print_error`, and keep its exit code. Add a test in `tests/docs/test_docs.py` (next to `test_docs_cli_generate_and_check`, line 352) that corrupts a generated page, runs `generate --check`, and checks exit code 1, an `Out-of-date documentation file:` line, and no `DocDefect(` text in the output.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs.py -k generate_and_check`
- [ ] 1.6 Update the 7 test files under `tests/docs/` that call `check_docs` or a collector to read `DocDefect.message` or the record fields. `git grep -n check_docs -- src` must show only `docs.py:124` and `docs.py:164` as callers, and both read records.
  - Verification: `$ uv run pytest -n 4 tests/docs/`
- [ ] 1.7 Run `uv run devops docs generate` and commit the generated `docs/commands/docs.md` for the new `--format` option.
  - Verification: `$ uv run devops docs check`

## 2. docs-audit reads the JSON document (behavior)

- [ ] 2.1 Add the failing tests in `tests/roadmap/steps/test_roadmap_step_docs_audit.py`: a valid document with a Python warning about a file of the clone on stderr gives only the document findings and no clone path; exit code 1 with non-JSON raises `ToolExecutionError`; an added key `severity` changes no finding; a stale-page record gives a `stale-generated-doc` finding with the path from the root; update the `docs check` fakes to the JSON document.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py`
- [ ] 2.2 Change `_check_stale_docs` to run `devops docs check --format json`, read the document through `_tool_json`, validate it as `DocsCheckDocument`, make one finding per record, and use the generated-page rules for the title.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py tests/commands/test_roadmap_step_docs_audit.py`
- [ ] 2.3 Delete `_STALE_PATTERNS`, `_DOCS_CHECK_DEFECT`, `_docs_check_defect`, `_DOCS_CHECK_RULE`, `_DOCS_CHECK_DEFECT_EXIT`, `_is_repository_page`, the comparison with `MESSAGES.docs.check_failed`, and the unused `re`, `is_ignored_by_git` and `MESSAGES` imports; update the module docstring.
  - Verification: `$ ! git grep -n -e _STALE_PATTERNS -e _DOCS_CHECK_DEFECT -e _docs_check_defect -e _is_repository_page -e _DOCS_CHECK_RULE src/devops_cli/roadmap/steps/docs_audit.py`
- [ ] 2.4 Update the parameterized cases of `test_a_failed_check_tool_stops_the_audit_with_an_error_that_names_it`. Remove the case `docs-check-names-no-defect` (exit code 1 and only the summary line; the step no longer reads the summary line). Change the case `docs-check-crashes` (exit code 1, a traceback on stderr, no stdout): the step now gives `devops docs check printed no JSON (exit code 1): ... RuntimeError: boom`, so its expected pattern changes from `devops docs check failed .*RuntimeError: boom` to `devops docs check printed no JSON .*RuntimeError: boom`. Keep the case `docs-check-fails-with-no-summary` (exit code 2, "Connection refused") and rename its id to `docs-check-exits-2`. Keep the other tool cases as they are. Add the case `docs-check-prints-no-json` (exit code 1, stdout `not-json`, pattern `devops docs check printed no JSON`).
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py -k failed_check_tool`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py`

## 3. Integration (checks)

- [ ] 3.1 Run the two test areas and the command tests.
  - Verification: `$ uv run pytest -n 4 tests/docs/ tests/roadmap/steps/test_roadmap_step_docs_audit.py tests/commands/test_roadmap_step_docs_audit.py`
- [ ] 3.2 Run the repository lint gate.
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 9546-read-the-docs-check-defects-as` after every task is ticked.
- Pending an agent: run `uv run devops docs check --format json` on the merged tree and post the JSON document (version 1, an empty `defects` list) in one comment on #9546.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
