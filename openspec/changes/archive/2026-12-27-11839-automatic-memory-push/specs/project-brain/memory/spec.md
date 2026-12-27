## MODIFIED Requirements

### Requirement: Push compares the notes with the brain and keeps no state
The push SHALL read the ids of the client with one call and SHALL send one record in each call. It SHALL send a note only when the brain does not hold its rev. It SHALL not send a text that the brain refuses as `wrong`, `purged` or, for this rev, `capacity`. The record of the last push SHALL decide nothing about what a push sends.

#### Scenario: Three pushes
- **WHEN** a test pushes three notes, pushes again, changes one note and pushes a third time
- **THEN** the pushes send 3, 0 and 1 records, before and after the accept step

#### Scenario: Damaged record
- **WHEN** the file with the record of the last push is damaged and a test pushes the same notes again
- **THEN** the push sends no record and counts the notes as `known`

## ADDED Requirements

### Requirement: The stdio server starts a push when the user turns it on
When `roadmap.brain.memory_push` is true and `roadmap.brain.url` has a value, `devops mcp serve` over `stdio` SHALL start `devops brain memory push` as a detached process, at most one time in 15 minutes for each repository. A fault of the start SHALL give a line on standard error and SHALL not stop the server. Each git call of the start SHALL end after at most 3 seconds.

#### Scenario: Starts in 15 minutes
- **WHEN** a server starts at minute 0, 1, 14.9, 15 and 16
- **THEN** the starts at minute 0 and 15 start one push each

#### Scenario: The push cannot start
- **WHEN** the start of the process fails, the state folder takes no file, or the settings cannot be loaded
- **THEN** the server starts and the standard error names the cause

#### Scenario: Slow git
- **WHEN** a git call of the start takes longer than 3 seconds
- **THEN** git is stopped, no push starts, and the standard error names `TimeoutExpired`

#### Scenario: Dry run of the server
- **WHEN** a user runs `devops mcp serve --dry-run` while a push is due
- **THEN** the plan lists the push before the start of the server, and nothing starts

### Requirement: One checkout of a repository pushes by itself
A second checkout of a repository has other notes and the same client. So a server SHALL start a push only from the checkout of the last push that did not fail. With no such push it SHALL start none and SHALL ask on standard error for one push by hand. In another checkout it SHALL start none and SHALL name the first one. A push by hand that does not fail SHALL take its checkout for the later starts.

#### Scenario: No push before
- **WHEN** a server starts in a checkout, and no push of the repository ended well on the workstation
- **THEN** no push starts, and the standard error asks to run `devops brain memory push` one time

#### Scenario: Second clone
- **WHEN** a server started a push in one clone, and a server starts in a second clone of the same repository, at once or an hour later
- **THEN** no push starts in the second clone, and the standard error names the first one

#### Scenario: Change of the checkout
- **WHEN** a person runs the push in the second clone
- **THEN** after 15 minutes a server start in the second clone pushes, and one in the first clone does not

#### Scenario: Failed push in a second clone
- **WHEN** a push in the second clone fails or is stopped by a signal
- **THEN** the later starts still push from the first clone only

### Requirement: A start with the default setting does nothing for the push
`roadmap.brain.memory_push` SHALL be false by default. When it is false, the URL has no value, or the transport is not `stdio`, a start of the server SHALL start no process, write no file and read no note.

#### Scenario: Default setting
- **WHEN** a server starts with no URL, with no setting, or with the setting on false
- **THEN** no process starts and the state folder does not exist

### Requirement: The push of a server has no stream of it
The push that a server starts SHALL have a session of its own and SHALL hold no stream of the server. The standard output of the server SHALL get no byte of it. The push SHALL run on when the server ends, and the server SHALL not wait for it. An ended push SHALL not stay as a zombie of the server.

#### Scenario: Start of the process
- **WHEN** a server starts a push
- **THEN** the call asks for a new session and for no output, and the standard output of the server is empty

#### Scenario: End of the server
- **WHEN** the server ends while the push runs
- **THEN** no thread of the server waits for the push

### Requirement: The config of a repository starts no push
The start of a push SHALL use the setting, the URL and `roadmap.brain.private_rules_path` only from the config of the user: the global config file, the file that `DEVOPS_CLI_CONFIG` names, or a variable. When the config file of the checkout sets one of them to another value, no push SHALL start, and one line on standard error SHALL name the settings.

#### Scenario: Config file of a clone
- **WHEN** the `config.yaml` of the checkout turns the push on or off, or names another URL or another private rule file than the config of the user
- **THEN** the server starts no push, and the standard error names the setting

### Requirement: The rules that a repository commits start no push
With no absolute path in `roadmap.brain.private_rules_path`, the checkout can hold the private rules that the gate reads. When git then tracks that file, or a link on the way to it, a server SHALL start no push, and one line on standard error SHALL name the file. A git that fails SHALL count as a file that git tracks. A file that the user names by an absolute path SHALL not need this check.

#### Scenario: Rule file of a clone
- **WHEN** a clone commits `.data/gitleaks/domain.toml`, or a link in its place, or a link in the place of `.data`
- **THEN** the server starts no push

#### Scenario: Rule file of the user
- **WHEN** git does not track the file, also when `.data` is a link that the user made
- **THEN** the push starts

#### Scenario: Versioned rule file of the user
- **WHEN** the config of the user names, by an absolute path, a rule file that git tracks
- **THEN** the push starts

#### Scenario: Relative path
- **WHEN** the config of the user names `.data/gitleaks/domain.toml`, and a clone commits that file
- **THEN** the server starts no push

### Requirement: A push with a time limit stops between two records
With `--max-seconds` the push SHALL start no call for a record after that time, SHALL let a call that started come to its end, and SHALL count the rest as `waiting` and exit 0. The push that the server starts SHALL have a limit of 50 seconds. A push without the option SHALL have no limit.

#### Scenario: 30 notes
- **WHEN** 30 notes wait and each write takes 2 seconds
- **THEN** the push with a limit of 50 seconds sends 25 records, the next one sends 5, and a push without the option sends 30

#### Scenario: Late list
- **WHEN** a note is gone and the list of the ids comes after the limit
- **THEN** the push ends no entry, and the next push ends it

### Requirement: The last push leaves a record
Each push that is no dry run SHALL keep the time of its start, its outcome (`finished`, `stopped`, `failed` or `not finished`), its cause, its counts, and the checkout of the last push that did not fail in one file for each repository in the state folder of the user, with mode 0600. It SHALL write `not finished` before the work. A state folder that takes no file SHALL not stop a push that a person starts.

#### Scenario: Failed and killed push
- **WHEN** a push gets a 503, finds no private rules, or is stopped by a signal
- **THEN** the record says `failed` with the cause for the first two, and `not finished` for the last one

#### Scenario: No word of a note
- **WHEN** a push sends one note and holds one back
- **THEN** the file holds the counts and no word of the two notes

### Requirement: The record holds no words of the server
The record SHALL hold no name, title or text of a note. An error in the words of the server can repeat an argument, so the record and `devops brain status` SHALL hold only the class of such an error. The output of the push that got the error SHALL hold its text.

#### Scenario: Refused argument
- **WHEN** the endpoint refuses a call with a text that repeats the title of a note
- **THEN** the push prints the text, and the state folder and the status hold `BrainEndpointError` and no word of the title
