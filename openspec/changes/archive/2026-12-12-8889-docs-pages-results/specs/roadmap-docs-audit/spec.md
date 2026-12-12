## MODIFIED Requirements

### Requirement: Conditional checks and repository configuration precedence
The step SHALL check `docs/**/*.md` and root `*.md` unless `layout` globs exist on the profile, omit `--config` when the clone holds a rumdl/markdownlint config, pass `--no-config` to rumdl when it holds none, restrict Vale to `hand-written` documents when `.vale.ini` exists, run `docs check` / `docs generate` / `docs drift` only when `src/devops_cli/` exists, and skip `docs drift` when the command is absent.

#### Scenario: Repository with no docs or without devops-cli exits cleanly
- **WHEN** A clone has no Markdown files or lacks `src/devops_cli/` or `devops docs drift` *(example)*.
- **THEN** No error is raised for missing optional checks and unsupported checks produce zero finding groups.

#### Scenario: A clone with no Markdown config
- **WHEN** a test runs the step on a clone with `docs/guide.md` and no rumdl or markdownlint config
- **THEN** the rumdl call holds `--no-config --enable MD038,MD051,MD057` and no `--config`, and the step writes no config file, so rumdl names each page by its path in the clone

## ADDED Requirements

### Requirement: A failed check tool stops the docs audit
A check tool of the step that fails SHALL stop the run with a `ToolExecutionError` that names the tool, its exit code and the last line of its output, masked. A tool fails on an exit code that it does not use for findings, or on output that is not its JSON shape. The step SHALL give no finding and no clean audit for a failed tool.

#### Scenario: Each failure of a check tool
- **WHEN** a test runs the step on a clone of devops-cli where rumdl prints `{}`, rumdl prints no JSON, rumdl exits 2, Vale exits 2, Vale prints no JSON, `docs check` exits 2 with "Connection refused", `docs generate` exits 1, `docs generate` prints no JSON, or the drift probe exits 1 with an import error
- **THEN** each run raises `ToolExecutionError` that names the tool or the last line of its output
