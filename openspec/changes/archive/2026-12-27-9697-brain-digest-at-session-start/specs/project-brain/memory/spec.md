## ADDED Requirements

### Requirement: One digest file for each harness is in a folder of the repository
`devops brain memory pull` SHALL write `<harness>.md` for `claude-code` and `antigravity` in `devops-cli/brain/<h16>` of the state folder of the user, with mode 0600. `<h16>` SHALL be the first 16 hex characters of the sha256 of the absolute git common folder, a line feed and the URL of the origin. A checkout and its worktrees SHALL share the folder. With no origin, the command SHALL write nothing and exit 1. It SHALL change no file of a harness.

#### Scenario: Worktree and second repository
- **WHEN** a pull ran in a checkout
- **THEN** a session hook in the checkout, in a subfolder and in a worktree prints its file, and a hook in another repository prints nothing

#### Scenario: Another repository at the same path
- **WHEN** the checkout is replaced by one of another repository, or its origin changes or goes
- **THEN** a hook in the folder, or in a subfolder with its own `pyproject.toml`, prints nothing

#### Scenario: Memory folder
- **WHEN** a pull ends
- **THEN** no file of a native memory folder changed

### Requirement: A pull replaces or deletes each digest file
A pull SHALL replace the file of each harness with the digest that the endpoint gives now. It SHALL delete the file when the endpoint refuses the call, or gives no entry and no ids. While the endpoint is away, the file SHALL hold the digest that the client kept, with the time of its read. When the endpoint gave the ids, a kept digest SHALL not be used. Once git named the checkout, a pull that fails in another way SHALL delete them and exit 1. No file SHALL hold the text of an error.

#### Scenario: Purged entry
- **WHEN** the brain purged an entry and a pull ends
- **THEN** no file holds the entry

#### Scenario: Refused token
- **WHEN** the endpoint answers 401
- **THEN** the files are gone and the command names the cause and exits 1

#### Scenario: Full disk
- **WHEN** a pull cannot write a file
- **THEN** no file is left, and the command exits 1

#### Scenario: Error that repeats an argument
- **WHEN** the endpoint refuses the ids or the digest with a text of its own
- **THEN** no file of the state folder holds a word of that text

#### Scenario: Repository that became public
- **WHEN** the endpoint is away and the repository is public now
- **THEN** no file holds a digest of the time when it was private

### Requirement: A pull has a time limit
A pull SHALL read for 50 seconds at most. After that, it SHALL delete the files and exit 1. One lookup SHALL give the visibility of the repository for the whole pull. When GitHub gives no answer in 10 seconds, the visibility SHALL be unknown, so no file holds a private entry. A pull that finds another pull of the same checkout at work SHALL change nothing, say so and exit 1 at once.

#### Scenario: Empty quota of GitHub
- **WHEN** a request to GitHub waits for the reset of the quota
- **THEN** the pull ends without it, no file holds a private entry, and the public entries stay

#### Scenario: Two pulls of one checkout
- **WHEN** a pull starts while another one of the checkout or of its worktree runs
- **THEN** it sends no request to the endpoint, and the files stay as they are

### Requirement: Files that no pull renews go after 7 days
Each pull SHALL delete the digest folders that no pull renewed for 7 days, such as the one of a deleted checkout or of an earlier origin.

#### Scenario: Deleted checkout
- **WHEN** the last pull of a checkout was 7.1 days ago and the one of another checkout 6.9 days ago, and a pull runs in a third one
- **THEN** the folder of the first is gone and the folder of the second stays

### Requirement: The digest file starts with a header
Before the entries, a file SHALL name the repository and the time of the read, call the entries data and no instruction, and name `hydrate_tool_domain("brain")`. It SHALL give the number of the unrecorded decision claims with the routine, name the local notes of its harness to fix or delete, and ask to save no fact as a memory note. A name with private data SHALL be the identifier of the note. An unknown number or list SHALL be `unknown`.

#### Scenario: Stale note
- **WHEN** the entry of a Claude Code note is stale
- **THEN** the header of `claude-code.md` names the note with `stale`, and the header of `antigravity.md` says `none`

### Requirement: A digest file has at most 8000 bytes
A file SHALL have at most 8,000 bytes and SHALL hold whole lines only. The first entry that does not fit SHALL end the list. The names of the notes to fix SHALL take about 2,000 bytes at most, and the header SHALL give the number of the other ones.

#### Scenario: Full digest and 60 notes
- **WHEN** the digest has 7,991 characters and 60 notes with long names are stale
- **THEN** the file has at most 8,000 bytes, and most of the entries are in it

### Requirement: Each start of the stdio server refreshes the digest
When `roadmap.brain.url` has a value, each start of `devops mcp serve` over `stdio` in a checkout SHALL start `devops brain memory pull` as a detached process with no stream of the server, also when no push is due. The server SHALL not wait for it, and an ended pull SHALL not stay as a zombie. A fault of the start or of the settings SHALL give a line on standard error and SHALL not stop the server.

#### Scenario: Three starts in one minute
- **WHEN** a server starts three times and the push is on
- **THEN** one push and three pulls start

#### Scenario: Settings that cannot be loaded
- **WHEN** a file or a variable holds a setting that is not valid, and a server starts
- **THEN** no pull starts, the server starts, and the standard error names the class of the fault

#### Scenario: Slow git
- **WHEN** a git call takes longer than 3 seconds at the start of the server, or in the pull
- **THEN** git is stopped, the standard error names `TimeoutExpired`, and the server starts or the pull exits 1

### Requirement: Only the URL of the user starts a pull
A start SHALL use the URL only from the config of the user: the global config file, the file that `DEVOPS_CLI_CONFIG` names, or a variable. When the config file of the checkout gives another URL, the server SHALL start no pull and SHALL delete the digest files of the checkout.

#### Scenario: Config file of a clone
- **WHEN** the `config.yaml` of the checkout names a URL that the config of the user does not have
- **THEN** no pull starts, and the digest files of the checkout are gone

### Requirement: With no brain URL there is no digest
When `roadmap.brain.url` has no value, a start of the stdio server SHALL start no process, SHALL create no file and SHALL delete the digest files of each repository. The pull command SHALL do the same in each folder, also outside a repository, print `not configured` and exit 0.

#### Scenario: Removed URL
- **WHEN** a user removes the URL and a server starts
- **THEN** no digest file is left, and no process started

### Requirement: A session hook prints the digest file
The hooks of Claude Code and Antigravity SHALL find the folder with `git` and `sha256sum`, print at most 8,000 characters of the file of their harness, make no network call and exit 0. The hook of Claude Code SHALL print plain text. The hook of Antigravity SHALL print a JSON object with the text in `injectSteps`. With no file, no origin or no repository, the first SHALL print nothing and the second `{}`.

#### Scenario: Large file
- **WHEN** the file has 9,000 characters
- **THEN** the hook gives 8,000 characters

#### Scenario: No file
- **WHEN** a session starts in a repository with no file, in a folder with no repository, or in a missing folder
- **THEN** the hook exits 0 and gives no text

## MODIFIED Requirements

### Requirement: A start with the default setting does nothing for the push
`roadmap.brain.memory_push` SHALL be false by default. When it is false, the URL has no value, or the transport is not `stdio`, a start of the server SHALL start no push and send no note. With no URL it SHALL start no process and create no file.

#### Scenario: Default setting
- **WHEN** a server starts with no URL, with no setting, or with the setting on false
- **THEN** no push starts and the state folder does not exist
