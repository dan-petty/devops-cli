# Proposal: #9519

## Why

The docs-audit step turns a failed check tool into a finding or into a clean audit (#9519):

- When `uv run devops docs check` exits non-zero with no stale-page line, for example on a DNS failure while uv syncs, `_check_stale_docs` gave a false `stale-generated-doc` finding on `docs/CLI_REFERENCE.md` that held the error text.
- `_run_rumdl` and `_run_vale_style` ignored the exit code and returned no finding when stdout was not JSON. A failed `docs generate` or drift probe also returned no finding. So a broken tool gave a clean audit.

The owner rule is "no swallowed errors", and #5161 judges the findings of each check family before it sets mode `on`.

`devops docs check` exits 1 for each kind of defect that it finds, not only for a stale generated page (`src/devops_cli/docs/generator.py`, `check_docs`). So exit code 1 with its summary line is a set of findings, and not a failure of the tool.

## What Changes

- Parse the output of rumdl, Vale, `docs generate` and `docs drift` with `_tool_json`: an exit code that the tool does not use for findings, output that is not JSON, or JSON of another type raises `ToolExecutionError`.
- Raise `ToolExecutionError` when the drift probe fails for a cause other than "no such command".
- `_check_stale_docs` raises `ToolExecutionError` when `docs check` exits with a code other than 1, or prints no summary line, or names no defect. Otherwise, each defect line gives a finding of the page that it names: the stale-page rules, or the rule `docs-check` for a `<file>:<line>` line. Delete the fallback finding.
- The error names the tool, the exit code and the end of the output on one line (at most 300 characters), masked, so the `Text` of an indented Vale error gets to the message.

## Capabilities

### Modified Capabilities

- `roadmap-docs-audit`: a failed check tool stops the run, and each defect line of `docs check` gives a finding.

## Impact

- A docs-audit run on a clone whose check tool fails now exits 1 with `result=failed` (#8889), where it gave a false finding or a clean audit before.
- A defect of `docs check` that is not a stale page, such as a code-span path that is not in git, gives a `docs-check` finding of its page, where it gave a false `stale-generated-doc` finding on `docs/CLI_REFERENCE.md` before.

The change fits one pull request. It shares the pull request of #8889, which edits the same file.

## Feasibility

- Vale 3.31.0, in the devcontainer and in the devtools 1.13.0 runner image, with `--output=JSON` exits 1 with an alert object, and exits 2 when its `StylesPath` does not exist. It writes the error to stderr as indented JSON (`"Text": "The StylesPath '...' doesn't exist."`, `"Code": "E201"`), so the last line of the output is `}`. The old parse read the empty stdout as a clean audit.
- `uv run devops docs check` with `UV_DEFAULT_INDEX` at a closed port exits 2 with `Connection refused` (skeptic pass of #8889).
- `devops docs check` prints one line for each defect and then `Documentation check failed. Run 'devops docs generate' to refresh documentation.`, and exits 1 (`src/devops_cli/commands/docs.py`, `check`). A code-span path that is not in git gives `docs/TESTING.md:295: code-span path '...' does not exist in git`.

## Existing Tool Considered

`ToolExecutionError` and `mask_secrets` exist in the project, and `json` parses the output. No new tool is necessary. The change deletes the fallback finding of `_check_stale_docs`. Cost: about 60k agent tokens and 1 hour.
