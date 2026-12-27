## ADDED Requirements

### Requirement: A plugin of the user gives a Kilo session the digest
The plugin SHALL add the text of `kilo.md` to the system prompt of each request of a session and of its subagents. It SHALL find the file for the folder of the session with the command of the Claude Code hook, and read it one time for each session. With no file, an empty file, no origin, no repository, an error, or a read that takes more than 3 seconds, it SHALL add no text and raise no error.

#### Scenario: One server and many repositories
- **WHEN** one Kilo server has sessions in a checkout, in its worktree, in a second repository and in one with no origin
- **THEN** the first two have the digest of their repository in the system prompt, the third has only its own, and the last has none

#### Scenario: The read hangs
- **WHEN** a program that finds the file does not end
- **THEN** the session gets its answer with no digest

#### Scenario: Other arguments
- **WHEN** Kilo calls the hook with no session or with no list for the texts
- **THEN** the hook adds no text and raises no error

#### Scenario: A pull while a session runs
- **WHEN** a pull replaces the file after the first request of a session
- **THEN** that session keeps its text, and the next session of the same server gets the new one

### Requirement: No hook takes a repository from the environment
The hooks of Claude Code, Antigravity and Kilo SHALL drop each variable by which the environment names a repository to git, such as `GIT_DIR`, before they look for the digest folder. A session SHALL get the digest of the repository of its folder only.

#### Scenario: A harness below a git hook
- **WHEN** the environment of a harness has `GIT_DIR`, `GIT_WORK_TREE` or `GIT_COMMON_DIR` of a repository with a digest, and a session runs in a second repository, in one with no origin or in a plain folder
- **THEN** the hook gives no text, and a session in a checkout with a digest still gets its own one

### Requirement: One command writes and removes the plugin of Kilo
`devops brain hooks install --harness kilo` SHALL write `kilo/plugins/devops-brain-digest.js` in the config folder of the user and no other file. `--uninstall` SHALL remove it. A run that finds the wanted state SHALL change nothing and exit 0. A file of this name with another first line SHALL stay, and the command SHALL exit 1. No other command SHALL write the plugin.

#### Scenario: Install and uninstall
- **WHEN** a user installs the plugin two times and removes it two times
- **THEN** the first run of each changes the one file, the second changes nothing, and `kilo.jsonc` stays as it is

#### Scenario: A file of the user
- **WHEN** a file of this name holds other code
- **THEN** the install and the uninstall exit 1 and the file stays

### Requirement: The contract test runs the plugin in the pinned Kilo
`make test-openspec` SHALL run the plugin in the `kilo` on `PATH` with a home folder of the test and a model endpoint on loopback, and SHALL assert no version of Kilo. With no `kilo`, the test SHALL skip, and with the variable `CI` it SHALL fail.

#### Scenario: An update breaks the plugin
- **WHEN** the devtools image has a Kilo that does not call the hook, and a person runs `make test-openspec`
- **THEN** the target fails

## MODIFIED Requirements

### Requirement: One digest file for each harness is in a folder of the repository
`devops brain memory pull` SHALL write `<harness>.md` for `claude-code`, `antigravity` and `kilo` in `devops-cli/brain/<h16>` of the state folder of the user, with mode 0600. `<h16>` SHALL be the first 16 hex characters of the sha256 of the absolute git common folder, a line feed and the URL of the origin. A checkout and its worktrees SHALL share it. With no origin, the command SHALL write nothing and exit 1. It SHALL change no file of a harness.

#### Scenario: Worktree and second repository
- **WHEN** a pull ran in a checkout
- **THEN** a session hook in the checkout, in a subfolder and in a worktree prints its file, and a hook in another repository prints nothing

#### Scenario: Another repository at the same path
- **WHEN** the checkout is replaced by one of another repository, or its origin changes or goes
- **THEN** a hook in the folder, or in a subfolder with its own `pyproject.toml`, prints nothing

#### Scenario: Memory folder
- **WHEN** a pull ends
- **THEN** no file of a native memory folder changed
