# Design

## Context

See `proposal.md` - Why. The current `devops docs check` writes each defect with `print_error` to stderr (`src/devops_cli/output/console.py:248`). `DocGenerator.check_docs` returns `list[str]` (`src/devops_cli/docs/generator.py:1959-2011`). The collectors return text lines (`path_collector.py:329-349`, `stale_issue.py:117-142`, `source_argv_collector.py:93-127`, `markdown_argv_collector.py:268-271`). `_check_stale_docs` parses the text and filters it (`docs_audit.py:422-479`). The step already reads JSON from rumdl, Vale and `docs drift` through `_tool_json` (`docs_audit.py:288-306`). The docs-audit step runs the check only on a clone that holds `src/devops_cli` (`docs_audit.py:678`).

## Goals / Non-Goals

**Goals:**

- One defect record shared by the collectors, `check_docs`, the command and the step.
- A JSON document with `version` 1 and the path from the root.
- No text parse in the step and no clone path in a finding.

**Non-Goals:**

- A SARIF document.
- A fallback to the text parse for an older runner.
- A change to the rules that the docs check finds.
- A change to `docs drift`.

## Decisions

### D1. The record lives in `src/devops_cli/docs/defects.py`

`DocDefect` holds `path`, `line`, `rule` and `message`. `DocsCheckDocument` holds `version` 1 and `defects`. The collectors, `generator.py`, `commands/docs.py` and `docs_audit.py` import it. The module imports only Pydantic, so it makes no import cycle.

- Rejected: the record in `generator.py`. The collectors import `generator.py`, which imports them, so the import is circular.
- Rejected: a record in each collector. Four shapes drift apart.

### D2. `--format text|json`, default `text`

`DocsCheckFormat` is a `StrEnum` with `TEXT` and `JSON`. `--format json` writes the document to stdout and writes no human line. `--format text` keeps the current lines.

- Rejected: reuse `DocsFormat` (`MARKDOWN`, `JSON`). `text` is not `markdown`.
- Rejected: a `--json` flag. The issue and the other commands use `--format json`.

### D3. `message` holds the full line with the path from the root

The text output prints `defect.message`; the step uses the same `message` as the finding text. The `path` and `line` are the structured form. This keeps the wording and line form of the text output and removes the clone path from the finding.

- Rejected: `message` without the path. The argv line `path:line owner: ...` has no colon after the line, so the command would need a rule-specific renderer.
- Rejected: `message` with the absolute path. It keeps the clone path in the finding, which is the defect.

### D4. The step reads the document with `_tool_json`

The step calls `devops docs check --format json`, passes the process to `_tool_json("devops docs check", proc, dict)`, and validates the result as `DocsCheckDocument`. The exit codes 0 and 1 are the tool's finding codes. Another code, non-JSON output, or a document of the wrong shape raises `_tool_failed`.

- Rejected: keep the text parse as a fallback. It keeps the defect, and the version skew analysis makes it unnecessary.
- Rejected: accept any JSON object. A wrong shape would give no finding and a clean audit.

### D5. No fallback for a runner older than the clone

The docs-audit step runs the check only on a clone that holds `src/devops_cli` (`docs_audit.py:678`), so the clone is devops-cli. The runner image is a release of `main`, and the clone is the head of `main`. The clone has `--format json` when the runner reads it. A fallback is not necessary.

- Rejected: try `--format json`, then the text parse. It keeps the text parse and the false findings.

### D6. The group title uses the generated-page rules

A group whose findings are all `stale-generated-doc`, `missing-generated-doc` or `missing-index-link` gets `regenerate stale doc <page>`. Any other group gets `fix the docs check defects of <page>`. The old `docs-check` rule is removed, so the test `test_a_docs_check_defect_of_another_kind_gives_a_finding_of_its_page` changes its rule to `code-span-path` and keeps its title.

- Rejected: keep `docs-check` as the rule for every non-stale defect. The JSON record carries the specific rule, and the step should keep it.

## Rejected alternatives

- **SARIF 2.1.0 through `to_sarif`.** `to_sarif` in `src/devops_cli/security/sarif.py` takes `NormalizedFinding` records with a severity and the outcomes of a scan. Each SARIF document needs a run, a tool driver and a rule list. The step needs 4 fields.
- **Text parse in the step.** `console.py:248` sends an error to stderr, and Python warnings also go to stderr. A warning line has the form `path:line`, so the step cannot tell it from a defect. PR #9529 needed a fix in 3 review rounds.
- **A record in `generator.py`.** The collectors import `generator.py` and `generator.py` imports the collectors, so the import is circular.
- **A `--json` flag.** The issue asks for `--format json`, and `_check_drift` reads `devops docs drift --format json` (`docs_audit.py:639`).

## Risks / Trade-offs

- **The text output path changes from absolute to relative for a stale, missing or index defect.** The wording and line form stay the same. The relative path is the fix for the clone path in the finding. `tests/docs/test_docs_check_json.py` checks the line, and the updated `tests/docs/` tests check the message.
- **`check_docs` can get an `output_dir` outside `DocGenerator.root_dir`.** The record path falls back to the path relative to `output_dir`, or the file name. The CLI's real run uses the repository `docs/` dir, so the JSON document holds the path from the root. The unit tests that pass a temporary `output_dir` check the message, not the path.
- **A runner older than the clone has no `--format`.** The step stops with `ToolExecutionError` (exit code 2). The version skew analysis says this cannot happen; a stop is safer than a false finding.

## Open Questions

None.
