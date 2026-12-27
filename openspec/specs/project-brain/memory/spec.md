# project-brain/memory Specification

## Purpose

The command `devops brain memory push`: which local memory notes of the agent harnesses it reads, the rules that make a brain proposal of a note, the local gate before the first request, and the comparison with the entries of the client, which needs no state file. The command `devops brain memory pull`: the digest file of each harness, its refresh with the stdio server, and the session hooks that print it.

## Requirements

### Requirement: Push reads the notes of the main checkout
`devops brain memory push` SHALL read the notes of the main checkout of the working folder, also from a linked worktree and from a clone below a workspace folder. It SHALL have no option that names another repository. Outside a checkout with an origin it SHALL exit 1 and send nothing.

#### Scenario: Worktree
- **WHEN** a test runs the push in a worktree and the main checkout has one note
- **THEN** the brain gets that note

#### Scenario: Clone below a workspace
- **WHEN** the clone is in the folder `repos/` of a workspace that is a checkout too
- **THEN** the push reads the notes of the clone

### Requirement: The Claude Code reader takes each regular note file
The reader SHALL take each regular `*.md` file directly in the memory folder that Claude Code names from the path of the checkout. It SHALL leave out `MEMORY.md`, each `hub-*.md`, each symbolic link and each subfolder. It SHALL ignore an unknown front matter key. The name of a note SHALL be its file name with no suffix, and its title SHALL be the `description`.

#### Scenario: Lists, links and folders
- **WHEN** the folder has two notes, `MEMORY.md`, `hub-tools.md`, a symbolic link and a note in a subfolder
- **THEN** the reader gives the two notes

### Requirement: The Kilo reader takes the lines of three files
The reader SHALL take the Kilo memory folder whose `manifest.json` field `canonical` is the main checkout. Each line `- key :: value` of `project.md`, `environment.md` and `corrections.md` SHALL be one note with the name `<file>:<key>` and the kind `insight`, `environment` or `lesson`.

#### Scenario: Two folders
- **WHEN** two Kilo folders name two checkouts
- **THEN** the reader gives only the notes of the folder that names the main checkout

### Requirement: The first of two Kilo lines with one key is the note
When two lines of a Kilo file have one key, the first SHALL be the note. Each later one SHALL stay local with the rule `duplicate_key`, and it SHALL end no entry.

#### Scenario: One key under two headings
- **WHEN** `project.md` has `- port :: One #1` below one heading and `- port :: Two #2` below another
- **THEN** the push sends the first line, and the quarantine has one line with `duplicate_key`

### Requirement: A note whose file is now a link keeps its entry
The readers SHALL follow no symbolic link. The entry of a Claude Code note whose file is now a link SHALL stay. When one of the three Kilo files is there and is no regular file, the push SHALL end no entry of a Kilo note.

#### Scenario: Note moved behind a link
- **WHEN** a test moves a sent note to another folder and puts a link in its place
- **THEN** the next push sends no tombstone

### Requirement: A note that is a copy of an entry is not sent
A note that cites `entry:<id>` SHALL not be sent, and it SHALL not count as a deleted note.

#### Scenario: Citing note
- **WHEN** a note cites `entry:0123456789ab`
- **THEN** the push sends no record for it and keeps the entry that it has

### Requirement: A note with no usable form stays local
The push SHALL hold a note back with `unparseable` when its front matter or its Kilo line cannot be read or its text is empty, with `too_large` over `roadmap.brain.entry_max_bytes`, and with `no_source` when it names no source. It SHALL keep the older text of such a note in the brain.

#### Scenario: Three notes
- **WHEN** one note has the front matter `name: [`, one is too large and one names no source
- **THEN** each has its rule, and the entry that one of them has stays active

### Requirement: A note that no command can take stops no other note
The endpoint takes a note as the arguments of a command. The push SHALL hold a note back with `unparseable` when its text or its name has a NUL byte or is no valid UTF-8, when its name starts with `-`, or when its date is outside the calendar in UTC. It SHALL send the notes after it.

#### Scenario: Four odd notes
- **WHEN** one note has the date `9999-12-31`, one a NUL byte, one half a character in its title and one a file name that starts with `-`
- **THEN** each has the rule `unparseable`, and the push sends the next note

### Requirement: The sources of a note name one place
The sources SHALL be the links `gh:`, `adr:`, `path:` and `url:`, each web address, `owner/name#12`, and `name #12` for a name of `service.repos`. A plain `#12` SHALL be an item of the checkout and `ADR 0044` one of its records, but only when the note names no other repository of `service.repos`. A web address that cannot be read, such as `https://[your-host]:80`, SHALL be no source.

#### Scenario: Plain number
- **WHEN** one note has `#12` and another has `#12` and the name of another repository
- **THEN** the first has the source `gh:acme/widgets#12`, and the second has no source from the number

### Requirement: The kind and the scope of a note follow fixed rules
A note with an owner decision marker (`owner YYYY-MM-DD`) SHALL be a `decision`. Else `feedback` SHALL give `lesson`, `reference` SHALL give `reference` and each other type SHALL give `insight`. A decision, a note that names two repositories of `service.repos` and a rule for each repository SHALL go to the owner scope. Each other note SHALL go to the repository of the checkout. Each note SHALL be private.

#### Scenario: Owner decision
- **WHEN** a `project` note has the text `owner 2026-12-13`
- **THEN** the record is a private `decision` of the owner scope

### Requirement: The validity dates of a note follow fixed rules
`valid_from` SHALL be the `modified` time of the front matter, or the time of the file. `review_by` SHALL be 60 days later for `insight` and `environment`, 90 days later for `reference` and `lesson`, and absent for `decision`. A note that states a measurement of a date SHALL have a `review_by` 30 days later.

#### Scenario: Dates
- **WHEN** an `insight` with `modified: 2026-01-01` has the text `measured 2026-01-01`
- **THEN** its `review_by` is 2026-01-31

### Requirement: The list of the security notes gives the security class
A note that `hub-security.md` links SHALL have the security class, also with no security word in its text. When that list exists and cannot be read, the push SHALL send nothing.

#### Scenario: Linked note
- **WHEN** `hub-security.md` links a note that has no security word
- **THEN** the record has the security class

### Requirement: A note for the user stays local
A note SHALL stay on the workstation with the rule `type_user` when its `type` is `user`, at the top of the front matter or in `metadata`, in small or capital letters and with or without spaces. A `type` that is no text SHALL give `unparseable`.

#### Scenario: User note
- **WHEN** a note with a source has `type: User`, or `type: user` at the top and `type: project` in `metadata`
- **THEN** the push sends no record for it, and the quarantine has one line with `type_user`

### Requirement: Each note passes the local gate before the first request
Before the first request, the push SHALL run the privacy gate with the private rules of the installation on each note, and one gitleaks run on the notes that are left. A secret, an email address, a device path or a private name SHALL hold a note back. The mark `gitleaks:allow` SHALL turn no rule off.

#### Scenario: Notes with private data
- **WHEN** the notes hold a token, an email address, a private host and a finding of gitleaks
- **THEN** the endpoint gets no record, and no request, output, log line or quarantine line holds a word of them

### Requirement: A gate that cannot run sends nothing
When the private rules or gitleaks are missing, or gitleaks fails, the push SHALL send no request, name the cause and exit 1. It SHALL check for each note that the gate had the private rules.

#### Scenario: Missing part
- **WHEN** a test runs the push with no gitleaks on the `PATH`, and with no private rule file
- **THEN** each run exits 1 with its cause and the endpoint gets no request

#### Scenario: Rules that go away
- **WHEN** the private rule file is deleted after the gate checked the first note
- **THEN** the push exits 1 and the endpoint gets no request

### Requirement: Push compares the notes with the brain and keeps no state
The push SHALL read the ids of the client with one call and SHALL send one record in each call. It SHALL send a note only when the brain does not hold its rev. It SHALL not send a text that the brain refuses as `wrong`, `purged` or, for this rev, `capacity`. The record of the last push SHALL decide nothing about what a push sends.

#### Scenario: Three pushes
- **WHEN** a test pushes three notes, pushes again, changes one note and pushes a third time
- **THEN** the pushes send 3, 0 and 1 records, before and after the accept step

#### Scenario: Damaged record
- **WHEN** the file with the record of the last push is damaged and a test pushes the same notes again
- **THEN** the push sends no record and counts the notes as `known`

### Requirement: A deleted note ends its entry
The push SHALL send one tombstone for an entry or a waiting proposal whose note is gone, in the scope of the entry. A note that a rule holds back for a secret, a private name or `type: user` SHALL count as gone. A note that moved to another scope SHALL end its entry in the old one.

#### Scenario: Deleted note
- **WHEN** one of three sent notes is deleted, before or after the accept step, in the repository or in the owner scope
- **THEN** the next push sends one tombstone, and the push after it sends none

#### Scenario: New secret
- **WHEN** a sent note gets a secret
- **THEN** the push sends a tombstone and no text, and the quarantine has one line

### Requirement: Push ends only an entry that it can judge
The push SHALL end an entry only when its row names the adapter `memory`, the repository of the checkout and a harness whose folder holds a note and was read to its end. A row with no harness SHALL end nothing.

#### Scenario: Other entries
- **WHEN** the client has an entry of another repository, one of `brain add` and one of a harness with no folder
- **THEN** the push ends none of them

#### Scenario: No folder and an older endpoint
- **WHEN** the memory folder is missing or empty, or the rows of the endpoint have no `harness`
- **THEN** the push sends no tombstone

### Requirement: Push refuses to end many entries
For each harness, the push SHALL count the active and waiting entries that it can judge. When it would end more than 10 % of them, and more than one, it SHALL send nothing and exit 1. An entry whose note moved to another scope SHALL not count. The output SHALL name the entries, the command that ends one of them, and the causes: a wrong folder, a rule that now holds notes back, or a second checkout.

#### Scenario: Wrong folder
- **WHEN** the client has 20 active and 200 retired entries of the checkout and no note of them is left
- **THEN** the endpoint gets the list call only, and the output names the entries

#### Scenario: Entries of others
- **WHEN** 10 entries of the checkout have no note, and the client has 100 entries of another repository, of `brain add` or of the other harness
- **THEN** the push sends nothing

### Requirement: One checkout of a repository pushes its notes
Two checkouts of a repository on one workstation have two folders of notes and the same client, and the rows of the brain name no checkout. The skill `project-brain` and the output of a stopped push SHALL say to push from one checkout of a repository only.

#### Scenario: Stopped push
- **WHEN** a push stops because it would end too many entries
- **THEN** its output has the words `Push from one checkout of a repository only`

### Requirement: The quarantine names a held note and holds no text
The push SHALL write one line for each note that stays local: the time, the rule, the adapter, the repository, the harness and the identifier. The line SHALL hold no name, title or text. A push SHALL replace the lines of the push before it for the same repository and SHALL keep each other line.

#### Scenario: Repaired note
- **WHEN** two notes have no source, and one of them gets a source before the next push
- **THEN** the quarantine has one line of the push, and the lines of other writes are as before

### Requirement: A note that the endpoint refuses for its form waits
After a 413 or `refused:schema`, the line of the note SHALL also hold its rev and the `max_schema` of the endpoint. The push SHALL send the note again only when one of the two changes.

#### Scenario: Upgrade of the endpoint
- **WHEN** the endpoint reads schema 1, a test pushes a note two times, and the endpoint then reads schema 2
- **THEN** the second push sends no record, and the third push sends the note

### Requirement: A failure of the endpoint ends the push
A failed call SHALL end the push with no retry, and the push SHALL print the cause, count the rest as `waiting` and exit 1. When the store takes no more proposals of the client for now, the push SHALL stop too, count the rest as `waiting` and exit 0.

#### Scenario: Refused token, outage and daily cap
- **WHEN** the endpoint answers 401 or 503, or the store takes one proposal a day
- **THEN** the push stops at that call, and a later push sends the rest

### Requirement: A dry run of the push sends nothing
With `--dry-run` the command SHALL make no request, start no gitleaks and write no quarantine line. It SHALL print one line for each note with its harness, its name, and its scope and kind or the rule that holds it back.

#### Scenario: Plan
- **WHEN** a test runs `devops brain memory push --dry-run` and `devops --dry-run brain memory push --json`
- **THEN** the plan has one row for each note and no title and no text, and the endpoint gets no request

### Requirement: Push with no endpoint does nothing
When `roadmap.brain.url` has no value, the command SHALL print `not configured`, send nothing and exit 0.

#### Scenario: No URL
- **WHEN** a test runs the push with no URL
- **THEN** it exits 0 with `not configured`

### Requirement: The result counts the notes and holds no title
The output SHALL give the number of notes for each outcome and for each rule that holds a note back. It SHALL name each note whose entry is stale or superseded, or that the brain refuses as `wrong`, `purged` or `capacity`, with `fix or delete this local note`. It SHALL give the identifier in place of a name that holds private data.

#### Scenario: Old entry
- **WHEN** the entry of one note is stale and the brain refuses another one as `wrong`
- **THEN** the output names both notes with their reasons

### Requirement: The push counts each note in a metric
The push SHALL add each note to `devops_cli_brain_memory_push_total` with its `harness` and one `outcome`: `created`, `updated`, `deleted`, `known`, `quarantined` or `waiting`.

#### Scenario: One push
- **WHEN** a push sends two notes and holds one back
- **THEN** the counter has 2 for `created` and 1 for `quarantined` of `claude-code`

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
`roadmap.brain.memory_push` SHALL be false by default. When it is false, the URL has no value, or the transport is not `stdio`, a start of the server SHALL start no push and send no note. With no URL it SHALL start no process and create no file.

#### Scenario: Default setting
- **WHEN** a server starts with no URL, with no setting, or with the setting on false
- **THEN** no push starts and the state folder does not exist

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
Each pull, and each start of the stdio server, SHALL delete the digest folders that no pull renewed for 7 days, such as the one of a deleted checkout or of an earlier origin. It SHALL also delete each `digest-<hash>.json` that the client kept for an outage and that nobody renewed for 7 days, also while the endpoint is away. It SHALL delete no other file of the state folder.

#### Scenario: Deleted checkout
- **WHEN** the last pull of a checkout was 7.1 days ago and the one of another checkout 6.9 days ago, and a pull runs in a third one
- **THEN** the folder of the first is gone and the folder of the second stays

#### Scenario: Kept digest
- **WHEN** one `digest-<hash>.json` is 8 days old and one is 6 days old, and a pull runs or a stdio server starts, also in a folder with no repository
- **THEN** the first file is gone and the second one stays

#### Scenario: Outage after 7 days with no renewal
- **WHEN** nobody renewed the digests for 7.1 days, and the endpoint does not answer a pull
- **THEN** the pull exits 1, and no digest file is left for the checkout

### Requirement: The cleanup of the digests follows no link and stops at no failure
Of a link in the state folder, the cleanup SHALL delete only the link and no file of its target. A digest that cannot be deleted SHALL keep no other one. With a URL it SHALL stop no pull. With no URL, a start of the stdio server SHALL then name the class of the failure on standard error, and the pull command SHALL exit 1.

#### Scenario: Link to a folder
- **WHEN** a link in the state folder points to a folder that is 8 days old and holds a `claude-code.md`, and a pull runs
- **THEN** the link is gone, and each file of its target stays

#### Scenario: Digest folder that nobody can write to
- **WHEN** no URL is set, one digest folder is read-only, and a server starts
- **THEN** the file of that folder stays, each kept digest is gone, and a line on standard error names `PermissionError`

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
When `roadmap.brain.url` has no value, a start of the stdio server SHALL start no process, SHALL create no file and SHALL delete the digest files of each repository, also each `digest-<hash>.json` that the client kept for an outage. The pull command SHALL do the same in each folder, also outside a repository, print `not configured` and exit 0.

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
