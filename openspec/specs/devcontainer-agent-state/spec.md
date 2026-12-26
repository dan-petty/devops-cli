# devcontainer-agent-state Specification

## Purpose

How `devops devcontainer export-state` and `import-state` move the settings and memory notes of the agents to a new workstation, with no credential in the archive.

## Requirements

### Requirement: An export holds the settings and notes of the agents
`devops devcontainer export-state <archive>` SHALL write each regular file of the `keep` rows of `STATE_ROWS` to a new tar file with mode 0600. The `keep` rows are the user settings of Claude Code, its memory notes, and the memory notes of Kilo. The archive SHALL name each file by its default path in the home folder, also when `CLAUDE_CONFIG_DIR` or `XDG_DATA_HOME` moves the folder.

#### Scenario: Each keep row
- **WHEN** a home folder holds settings, notes of Claude Code and notes of Kilo
- **AND** a test runs `devops devcontainer export-state`
- **THEN** the archive holds each of these files and no other file
- **AND** the archive has mode 0600

### Requirement: An export refuses to write a useless or a second archive
`devops devcontainer export-state <archive>` SHALL exit with a nonzero code and write no file when the archive exists, or when it finds no file to export.

#### Scenario: An archive that exists
- **WHEN** the path of the archive holds a file
- **THEN** the command exits 1 and the file is unchanged

### Requirement: An archive holds no credential
The archive SHALL hold no file of a `credential` row. It SHALL hold no link, no file of a linked folder, and no file in which `find_secret` finds a secret. The command SHALL name each file that it left out with the reason, and never print the secret. The output SHALL name each `rebuild` row and each `credential` row with the step to do on the new workstation.

#### Scenario: Planted credentials
- **WHEN** the home folder holds a file of each `credential` row
- **THEN** the archive holds none of them
- **AND** the output names each `credential` row

#### Scenario: A linked memory folder
- **WHEN** a memory folder is a link to a folder of credentials
- **THEN** the archive holds no file of that folder
- **AND** the output names the link

#### Scenario: A note with a token
- **WHEN** a memory note holds a GitHub token
- **THEN** the archive does not hold the note
- **AND** the output names the note and the line, and does not hold the token

### Requirement: An import names the memory folders for the new checkout path
`devops devcontainer import-state <archive>` SHALL accept `--map <old>=<new>` more than one time, with two absolute paths. It SHALL rename the memory folder of the old path to the name that Claude Code and Kilo give to the new path. The command SHALL exit with a nonzero code and write no file when the archive holds no folder of an old path, when two files get one path, or when a path is too long for a known name.

#### Scenario: A checkout at a new path
- **WHEN** the archive holds notes of the checkout `/workspaces/app`
- **AND** the import runs with `--map /workspaces/app=/workspaces/dev/repos/my_app.v2`
- **THEN** the notes are in `.claude/projects/-workspaces-dev-repos-my-app-v2/memory/`
- **AND** the notes of a project with no map keep their folder

#### Scenario: A map with no folder
- **WHEN** `--map` names an old path that the archive does not hold
- **THEN** the command exits 1, names the path and writes no file

### Requirement: An import accepts only the files that an export writes
The command SHALL read the whole archive before it writes. It SHALL exit with a nonzero code and write no file when a member is not a regular file, when its name is absolute or holds `..`, or when it belongs to no `keep` row.

#### Scenario: A member outside the home folder
- **WHEN** the archive holds settings and a member `../outside.md`
- **THEN** the command exits 1, names the member and writes no file

### Requirement: An import loses no file of the new workstation
The command SHALL copy a file to a backup folder before it replaces it, and print the folder. It SHALL keep a memory note that is as new as the note of the archive or newer, and name it. A second import of the same archive SHALL change no file.

#### Scenario: Newer settings
- **WHEN** `settings.json` on the new workstation differs from the one in the archive
- **THEN** the command writes the archived settings
- **AND** the backup folder holds the earlier file

#### Scenario: A newer note
- **WHEN** a memory note changed on the new workstation after the archived note
- **THEN** the note is unchanged and the output names it

#### Scenario: A second import
- **WHEN** the same import runs two times
- **THEN** the second run changes no file and gives each file the status `unchanged`

### Requirement: A preview writes no file
Both commands SHALL accept `--dry-run`, which writes no file and prints what a run does, and `--json`, which prints one JSON object.

#### Scenario: Preview of an import
- **WHEN** a test runs `import-state` with `--dry-run --json`
- **THEN** the object gives the path and the status of each file
- **AND** the home folder is unchanged

### Requirement: Refuse a missing new import path
`devops devcontainer import-state <archive>` SHALL exit 1, name the path, and write no file when a `--map` new path is not an existing directory on the workstation.

#### Scenario: Real import with a missing new path
- **WHEN** a test runs `devops devcontainer import-state <archive> --map /workspaces/app=/workspaces/missing` with an archive that holds notes for `/workspaces/app`
- **AND** `/workspaces/missing` is no directory on the workstation
- **THEN** the command exits 1, names `/workspaces/missing`, and writes no file

### Requirement: Refuse a missing new path in a dry run
A dry run SHALL apply the same new-path validation as a real import.

#### Scenario: Dry run with a missing new path
- **WHEN** a test runs `devops devcontainer import-state <archive> --map /workspaces/app=/workspaces/missing --dry-run`
- **AND** `/workspaces/missing` is no directory on the workstation
- **THEN** the command exits 1, names `/workspaces/missing`, and writes no file

### Requirement: Name each memory folder that receives files
The non-JSON output of an import and a dry run SHALL name each Claude Code and Kilo memory folder that receives at least one planned file.

#### Scenario: Import output lists target memory folders
- **WHEN** a test runs an import and a dry run without `--json` for an archive whose moved notes go to a Claude Code memory folder and a Kilo memory folder
- **THEN** each output names both target memory folders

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

### Requirement: A note with the path of a file is in the archive
The archive SHALL hold a memory note in which the word `token` stands before the path of a file and that holds no secret.

#### Scenario: The path of a document and of a mounted file
- **WHEN** one memory note holds ``The token: `docs/TESTING.md` tells how.`` and another holds `x-token=/var/run/secrets/app/token`
- **THEN** the archive holds the two notes
- **AND** the list of files that the command left out is empty

### Requirement: The help says why no option includes a file
`devops devcontainer export-state` SHALL have no option that includes a file that the command left out. Its help SHALL say so and give the reason and the step to do by hand.

#### Scenario: The help of the export
- **WHEN** a person runs `devops devcontainer export-state --help`
- **THEN** the text says that no option includes a file that it left out, because such an option goes around the check for secrets
