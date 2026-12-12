## ADDED Requirements

### Requirement: A failed check tool stops the docs audit
A check tool of the step that fails SHALL stop the run with a `ToolExecutionError` that names the tool, its exit code and the end of its output on one line, at most 300 characters, masked. A tool fails on an exit code that it does not use for findings, or on output that is not its JSON shape. The step SHALL give no finding and no clean audit for a failed tool.

#### Scenario: Each failure of a check tool
- **WHEN** a test runs the step on a clone of devops-cli where rumdl prints `{}`, rumdl prints no JSON, rumdl exits 2, Vale exits 2 with an indented JSON error on stderr, Vale prints no JSON, `docs check` exits 2 with "Connection refused", `docs check` exits 1 with a traceback and no summary line, `docs check` prints its summary line and no defect line, `docs generate` exits 1, `docs generate` prints no JSON, or the drift probe exits 1 with an import error
- **THEN** each run raises `ToolExecutionError` that names the tool or the end of its output, and the error of Vale holds the `Text` field of its JSON error

### Requirement: Each defect line of docs check gives a finding
`devops docs check` exits 1 with its summary line `Documentation check failed. ...` when it finds defects. Then the step SHALL give one finding for each defect line, group the findings by page in the check `stale-docs`, and go on with the other checks. A stale or missing generated page and a missing index link SHALL keep their rules. A line that starts with `<file>:<line>` SHALL get the rule `docs-check`. Exit code 1 with no summary line SHALL be a failed tool.

#### Scenario: A code-span path that is not in git and a stale page
- **WHEN** a test runs the step on a clone of devops-cli where `docs check` exits 1 with the line `docs/TESTING.md:295: code-span path 'src/devops_cli/not_there_xyz.py' does not exist in git`, the line of a stale `docs/CLI_REFERENCE.md` and the summary line
- **THEN** the step gives a `stale-docs` group for `docs/CLI_REFERENCE.md` with the rule `stale-generated-doc`, and a `stale-docs` group for `docs/TESTING.md` with the title `fix the docs check defects of docs/TESTING.md` and the rule `docs-check`

### Requirement: A defect line of docs check names a page of the clone
A defect line of `devops docs check` SHALL give a finding only when its file, after the normalization of the path, is a relative path in the clone that git does not ignore. A Python warning line that names a host path, or a path under `.venv`, SHALL give no finding.

#### Scenario: Python warning lines on stderr
- **WHEN** a test runs the step on a clone of devops-cli where `docs check` exits 1 with a defect line of `docs/TESTING.md` and the summary line on stdout, and with a warning line of a host path and a warning line of a path under `.venv` on stderr
- **THEN** the step gives one `stale-docs` group, for `docs/TESTING.md`
