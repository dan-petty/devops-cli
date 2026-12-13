# Proposal

## Why

The docs-audit step reads the defects of `devops docs check` from the text that the command writes for a person. The command writes each defect line and its summary line with `print_error`, which writes to stderr. Python writes warnings to stderr too. A defect line and a warning line can both have the form `path:line`, so the step cannot tell them apart. PR #9529 needed a fix in each of its 3 review rounds for this parse, and AGENTS.md rule 2 allows no second fix on a fix. A stale page and a missing page also put the absolute path of the clone into the finding text. This change gives the check a JSON document, reads it in the step, and removes the text parse (#9546).

## What Changes

- Add a defect record in `src/devops_cli/docs/defects.py`: `path` from the repository root, `line` or `null`, `rule`, and `message`.
- Change the docs check collectors and `DocGenerator.check_docs` to return the defect records, not text lines. The text output of `devops docs check` keeps its wording and one line for each defect, with the path from the root.
- Add `--format text|json` to `devops docs check`, default `text`. With `json`, the command writes `{"version": 1, "defects": [...]}` to stdout, writes no human defect line, and exits 0 with no defect and 1 with defects. The document holds no clone path.
- Change `_check_stale_docs` to run `devops docs check --format json`, read the document through `_tool_json`, and make each finding from one record. A warning on stderr gives no finding. Another exit code, output that is not JSON, or a document of the wrong shape raises `ToolExecutionError`.
- Remove the text parse from `docs_audit.py`: `_STALE_PATTERNS`, `_DOCS_CHECK_DEFECT`, `_docs_check_defect`, `_is_repository_page`, the comparison with `MESSAGES.docs.check_failed`, and the `_normalize_repo_path` call for these lines.
- The change fits one pull request.

## Capabilities

### New Capabilities

- `docs-check-json`: the JSON defect document of `devops docs check` and the defect record that the collectors and `check_docs` produce.

### Modified Capabilities

- `roadmap-docs-audit`: the step reads the JSON document and gives no finding from stderr text.

## Impact

`src/devops_cli/commands/docs.py`, the new `src/devops_cli/docs/defects.py`, `src/devops_cli/docs/generator.py`, `path_collector.py`, `stale_issue.py`, `source_argv_collector.py`, `markdown_argv_collector.py`, `src/devops_cli/roadmap/steps/docs_audit.py`, `src/devops_cli/lang/en/help.py`, the generated `docs/commands/docs.md`, and the tests under `tests/docs/` and `tests/roadmap/steps/`. No new dependency.

## Feasibility

The premise is confirmed against the current `main` (`07750a359`, the merge of #9529):

- `src/devops_cli/commands/docs.py:147-170` gives `devops docs check` only `--output-dir`.
- `src/devops_cli/docs/generator.py:1959-2011` returns `tuple[bool, list[str]]` and writes `target_path` and `index_file` into the text.
- `src/devops_cli/roadmap/steps/docs_audit.py:107-116` holds `_STALE_PATTERNS` and `_DOCS_CHECK_DEFECT`; `:422-479` parses stdout and stderr and filters with `_is_repository_page`.
- `src/devops_cli/output/console.py:248` sends an error line to stderr.
- `src/devops_cli/docs/path_collector.py:329-349`, `stale_issue.py:117-142`, `source_argv_collector.py:93-127` and `markdown_argv_collector.py:268-271` return text lines.

The issue gives the line numbers of the PR #9529 head `688f48e54`. This checkout holds the merge `07750a359`, with the same parse and filter. The reproduction in the issue was not run on this checkout because the PR head is not in it.

## Existing Tool Considered

The alternatives check of 2026-12-12 found no tool that reports the stale-page, missing-page or index defects of the project generator. SARIF 2.1.0 is possible, but `to_sarif` in `src/devops_cli/security/sarif.py` takes `NormalizedFinding` records with a severity and the outcomes of a scan, and each document needs a run, a tool driver and a rule list. The step needs only the path, the line, the rule and the message. A `--format json` option of our own command is the simplest form that `_tool_json` can read, as it reads rumdl, Vale and `docs drift`. The written cost is about 120,000 agent tokens and 3 hours: the record in 4 collector modules and `check_docs`, the option, the reader and the tests.

The change deletes the text parse (`_STALE_PATTERNS`, `_DOCS_CHECK_DEFECT`, `_docs_check_defect`, `_is_repository_page`, the `MESSAGES.docs.check_failed` comparison) and the `list[str]` returns of the collectors and `check_docs`.
