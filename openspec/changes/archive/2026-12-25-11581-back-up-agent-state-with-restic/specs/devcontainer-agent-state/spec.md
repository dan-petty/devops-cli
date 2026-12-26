## ADDED Requirements

### Requirement: An archive goes through a pipe
`export-state -` SHALL write the archive to stdout, and `import-state -` SHALL read it from stdin. With `-`, both commands SHALL write their messages to stderr.

#### Scenario: Export into import
- **WHEN** a test gives the stdout of `export-state -` to `import-state -` for a second home folder
- **THEN** the files of the two home folders are equal
- **AND** the stdout of the export holds only the archive

### Requirement: An export holds the named files of a workspace folder
`export-state --workspace <folder>` SHALL add each file of `WORKSPACE_ROWS` in the folder. It SHALL add nothing when the folder is in a git repository or is the home folder. The secret and link checks of an archive SHALL apply to these files.

#### Scenario: A folder in no git repository
- **WHEN** the folder holds `config.yaml`, `AGENTS.md`, `CLAUDE.md`, `.mcp.json`, `.claude/`, `.vscode/` and `.devcontainer/`, and also a `.venv`, a cache, a clone and `.claude/.credentials.json`
- **THEN** the archive holds the named files and none of the others

#### Scenario: A git repository
- **WHEN** the folder holds `.git`
- **THEN** the archive holds no file of the folder

#### Scenario: A file with a token
- **WHEN** `.mcp.json` holds a GitHub token
- **THEN** the archive does not hold the file, and the output names the file and not the token

### Requirement: An import restores the workspace files to one folder
`import-state --workspace <folder>` SHALL write the workspace files of the archive to the folder. It SHALL keep an existing `config.yaml` and each path through a link, and name them. When the archive holds workspace files and the folder is missing, in a git repository or the home folder, the command SHALL exit 1 and write no file.

#### Scenario: Existing files
- **WHEN** the folder holds a different `config.yaml` and a different `AGENTS.md`
- **THEN** `config.yaml` is unchanged and has the status `kept`
- **AND** the archived `AGENTS.md` replaces the other one, and the backup folder holds a copy

#### Scenario: No folder
- **WHEN** the archive holds workspace files and the command has no `--workspace`
- **THEN** the command exits 1, names `--workspace` and writes no file

#### Scenario: A linked skill
- **WHEN** `.claude/skills/own` of the folder is a link to another folder
- **THEN** the import writes no file to the other folder
