## MODIFIED Requirements

### Requirement: Conditional checks and repository configuration precedence
The step SHALL check `docs/**/*.md` and root `*.md` unless `layout` globs exist on the profile, omit `--config` when the clone holds a rumdl/markdownlint config, pass `--no-config` to rumdl when it holds none, restrict Vale to `hand-written` documents when `.vale.ini` exists, run `docs check` / `docs generate` / `docs drift` only when `src/devops_cli/` exists, and skip `docs drift` when the command is absent.

#### Scenario: Repository with no docs or without devops-cli exits cleanly
- **WHEN** A clone has no Markdown files or lacks `src/devops_cli/` or `devops docs drift` *(example)*.
- **THEN** No error is raised for missing optional checks and unsupported checks produce zero finding groups.

#### Scenario: A clone with no Markdown config
- **WHEN** a test runs the step on a clone with `docs/guide.md` and no rumdl or markdownlint config
- **THEN** the rumdl call holds `--no-config --enable MD038,MD051,MD057` and no `--config`, and the step writes no config file, so rumdl names each page by its path in the clone
