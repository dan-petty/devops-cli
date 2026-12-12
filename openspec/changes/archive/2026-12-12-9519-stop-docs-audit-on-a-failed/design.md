# Design

## Decisions

- **Strict parse of each check tool.** `_tool_json` accepts the exit codes of a tool that found defects (0 and 1 for rumdl, Vale and drift, 0 for `docs generate`) and output of the expected JSON type. Any other result raises `ToolExecutionError`.
- **The summary line of `docs check` marks its findings.** Exit code 1 with the summary line `MESSAGES.docs.check_failed` is a set of findings. Exit code 2 (a uv error) or 1 with no summary line (a Python crash) is a failure of the tool.
- **One rule for each other defect of `docs check`.** A line that starts with `<file>:<line>` gets the rule `docs-check` in the check `stale-docs`, the family of `docs check` (#5155). The file must have an extension, so a time stamp is no defect line. A group with only `docs-check` findings gets the title `fix the docs check defects of <page>`.
- **One line of output in the error.** The error joins the output into one line and keeps its last 300 characters, masked, because Vale writes its error as indented JSON.

## Rejected alternatives

- **Keep the fallback finding of `docs check` and add a warning.** The finding stays false, and #5161 judges findings, not warnings.
- **Raise when `docs check` names no stale page.** A real defect of another kind then stops the whole audit, and the error says that the tool broke.
- **A new check name for the other defects of `docs check`.** The design of #5155 puts each `docs check` failure in `stale-docs`, and the precision gate of #5161 counts each check family.
