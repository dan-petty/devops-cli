# roadmap-stage/premise Specification

## Purpose
The premise probes that the stage job runs at the staging commit. The probes read bare names, cited fields and the preconditions of a called function.

## Requirements

### Requirement: The job probes the premise at the staging commit
In its phase `prepare`, before the phase `agent`, the stage job SHALL probe each path and each identifier that the issue cites at the staging commit, and SHALL write the lines of the probe as the probe text. A missing path SHALL be probed for the commit that deleted or renamed it, and an identifier with no definition for the commit that last added or removed its text.

#### Scenario: Probe output holds a line for each cited item
- **WHEN** the job plans an issue that cites a file of the staging commit and a function that the commit defines
- **THEN** the probe text holds a line that says the file is present and a line that names the definition of the function

#### Scenario: A removed identifier names its removal commit
- **WHEN** the issue cites `validate_url`, which a commit removed from the history before the staging commit
- **THEN** the probe text says that the identifier has no definition and names that commit

#### Scenario: A removed path names its removal commit
- **WHEN** the issue cites a path that a commit deleted
- **THEN** the probe text says that the path is missing and names the commit that deleted it

#### Scenario: A thing that never existed
- **WHEN** the issue cites a path that no commit ever held
- **THEN** the probe text says that the path is missing and that no commit in the history deleted or renamed it

#### Scenario: A backtick text that is no path and no identifier
- **WHEN** the issue holds the backtick texts `git log -S x`, `owner/repo` and the number 0.41
- **THEN** the probe text holds no line for any of them

### Requirement: The probes are bounded and read-only
The probes of one item SHALL run at most 10 git commands. When the issue cites more items than the bound allows, the probe SHALL stop at the bound and list the items it did not probe. The probe SHALL list an identifier as not probed when its definition lookup is undecided, as when only files of other languages name it and one command is left. Every probe command SHALL be `git cat-file`, `git grep` or `git log`, and no probe SHALL change the checkout.

#### Scenario: The bound stops the probes
- **WHEN** the issue cites 12 paths that the commit holds
- **THEN** the probe runs 10 commands and the probe text lists 2 paths as not probed

#### Scenario: The bound leaves a Rust function undecided
- **WHEN** the issue cites 9 paths that the commit holds and then a function that only a Rust file of the commit defines
- **THEN** the probe runs 10 commands, lists the function as not probed, and does not say that it has no definition

#### Scenario: A cut read leaves a Rust function undecided
- **WHEN** 21 Rust files call `shared_helper`, and only `src/z_util.rs`, which is after them in path order, defines it
- **THEN** the probe lists `shared_helper` as not probed and does not say that it has no definition

#### Scenario: Only reading commands
- **WHEN** the probe runs for an issue that cites a missing path, a missing identifier and a present path
- **THEN** every command it ran is `cat-file`, `grep` or `log`, and `git status --porcelain` of the checkout is empty

### Requirement: The probe names the files of a cited bare name
When a cited path is no file at the root of the staging commit and the staged tree holds files with the same name under a folder, the stage probe SHALL name those files and give the existing file as the candidate.

#### Scenario: Cited bare name with a file under a folder
- **WHEN** The issue cites `stage_specs.py`, the staging commit holds no root `stage_specs.py`, and `src/devops_cli/roadmap/stage/stage_specs.py` is a file of the commit.
- **THEN** The probe line for `stage_specs.py` says the path is no file at the root of the staging commit, names `src/devops_cli/roadmap/stage/stage_specs.py` as the candidate, and lists `stage_specs.py` in `missing`.

#### Scenario: Cited root file lists no same-name file
- **WHEN** The issue cites `README.md` and the staging commit holds `README.md` at the root.
- **THEN** The probe reports `README.md` as a file of the staging commit and lists no other file.

#### Scenario: Missing path with no same-name file keeps its line
- **WHEN** The issue cites `src/devops_cli/never.py`, the staging commit holds no such file, and no file of the commit has the name `never.py`.
- **THEN** The probe reports the path as no file of the staging commit and names no candidate.

#### Scenario: Same-name files stay bounded
- **WHEN** Six files of the staged tree carry the name of the cited path and the root holds none of them.
- **THEN** The probe names at most five of them, in sorted order.

### Requirement: A cited class field is probed at the staging commit
The premise probe SHALL read a cited `Class.field` reference as a class field when the staging
commit defines the class, and SHALL name the file and line of the field when the class defines it.

#### Scenario: A class that defines the cited field
- **WHEN** The issue body cites `PullStatus.labels` and `PullStatus` at the staging commit defines `labels`
- **THEN** The probe text says that `PullStatus` defines `labels` at its file and line, and the reference is not in the probe's missing list

#### Scenario: A class without the cited field
- **WHEN** The issue body cites `PullStatus.unknown_field` and `PullStatus` at the staging commit defines no `unknown_field`
- **THEN** The probe text says that `PullStatus` defines no `unknown_field`, and the reference is in the probe's missing list

#### Scenario: The cited dotted reference names a class
- **WHEN** The issue body cites `PullStatus.labels` and the staging commit defines the class `PullStatus`
- **THEN** The probe text holds no line that says the path `PullStatus.labels` is no file of the staging commit

### Requirement: Bounded read-only field probe
The field probe MUST count each git command against `CONST_ROADMAP_STAGE_PROBE_MAX_COMMANDS` and
MUST leave the checkout unchanged.

#### Scenario: A probe of cited fields
- **WHEN** The probe reads a cited class field at the staging commit
- **THEN** The probe reports its command count against `CONST_ROADMAP_STAGE_PROBE_MAX_COMMANDS`, and `git status --porcelain` of the checkout stays empty

### Requirement: The stage job checks a stated CI job-time limit
In its phase `prepare`, before the phase `agent`, the stage job SHALL read the CI check name and the duration limit that the item body states, compare the limit with the mean of the check's last 20 runs on the default branch, and return the item to New with the evidence when the mean is over the limit. A mean equal to the limit SHALL pass. An item that states no limit SHALL make no job-time read.

#### Scenario: The body states a limit
- **WHEN** the body states that the `Tests & Coverage` average job duration stays under 300 s
- **THEN** the parse returns the check `Tests & Coverage` and the limit 300 s

#### Scenario: The mean is over the limit
- **WHEN** the stated limit is 300 s and the last 20 runs average 328 s
- **THEN** the check reports the check, the mean, the sample size and the limit, and the item returns to New with no branch and no agent run

#### Scenario: The mean equals the limit
- **WHEN** the stated limit is 300 s and the mean is 300 s
- **THEN** the check reports no failure and the stage job stages the item

#### Scenario: The read fails twice
- **WHEN** the job-time read fails twice
- **THEN** the item stays Ready with the `ci_infra` failure and the job creates no branch and runs no agent

### Requirement: A repository with no CI workflow has no job-time check
When the repository of an item has no workflow `ci.yml`, the stage job SHALL stage the item as one whose limit it cannot check, and SHALL record no infrastructure failure.

#### Scenario: A repository with no `ci.yml`
- **WHEN** the body of an item states a job-time limit and GitHub answers 404 for the runs of `ci.yml`
- **THEN** the item stays Ready and the job continues to the phase `agent`

### Requirement: A CI job-time limit names a job
The stage job SHALL read a CI job-time limit only from a sentence that holds the check name in a code span, then the word "job", then "under" and a number of seconds.

#### Scenario: A limit that states no job
- **WHEN** the body states that `NodeRebooted` stays true while node uptime is under 1800 seconds
- **THEN** the parse returns no limit and the stage job makes no job-time read

### Requirement: The probe names the test module of a cited function
The stage probe SHALL name, for each cited identifier that the staging commit defines, the test modules whose text holds the name as a word, and SHALL say that no test module names the identifier when none does. It SHALL read the test modules of all cited identifiers with one git command, and SHALL say so when its command bound leaves the listing out.

#### Scenario: A cited function has a test module
- **WHEN** the issue cites a function whose name a test module of the staging commit holds
- **THEN** the probe text holds a line that names that test module for the function

#### Scenario: A cited function has no test module
- **WHEN** no test module of the staging commit holds the name of a cited function
- **THEN** the probe text holds a line that says that no test module names the function

#### Scenario: The command bound leaves the listing out
- **WHEN** the probe has no git command left when it reads the test modules
- **THEN** the probe text holds a line that says that the bound left the test module listing out

### Requirement: A stopped name history search says so
When the `git log -n1` command of a missing identifier exits with a code other than 0, the stage probe SHALL write a line that says that the history search did not finish, and SHALL write `MESSAGES.roadmap.stage_probe_name_never` only when the command exits with code 0 and finds no commit.

#### Scenario: The text search of a name times out
- **WHEN** the probe of an issue that cites a name with no definition at the staging commit runs `git log -n1 -S<name>` and `git_result` returns `(124, "git command timed out after 15 seconds")`
- **THEN** the probe line holds the text of `MESSAGES.roadmap.stage_probe_name_search_failed` and holds no text of `MESSAGES.roadmap.stage_probe_name_never`

#### Scenario: The text search of a name fails with another code
- **WHEN** the probe runs `git log -n1 -S<name>` and `git_result` returns `(1, "fatal: bad revision")`
- **THEN** the probe line holds the text of `MESSAGES.roadmap.stage_probe_name_search_failed` and holds no text of `MESSAGES.roadmap.stage_probe_name_never`

### Requirement: A stopped path history search says so
When the `git log -n1` command of a missing path exits with a code other than 0, the stage probe SHALL write a line that says that the history search did not finish, and SHALL write `MESSAGES.roadmap.stage_probe_path_never` only when the command exits with code 0 and finds no commit.

#### Scenario: The removal search of a path times out
- **WHEN** the probe of an issue that cites a path that the staging commit lacks runs `git log -n1 --diff-filter=DR` for that path and `git_result` returns `(124, "git command timed out after 15 seconds")`
- **THEN** the probe line holds the text of `MESSAGES.roadmap.stage_probe_path_search_failed` and holds no text of `MESSAGES.roadmap.stage_probe_path_never`

### Requirement: A completed history search with no commit keeps its text
When the `git log -n1` command exits with code 0 and finds no commit, the stage probe SHALL write `MESSAGES.roadmap.stage_probe_name_never` for a name and `MESSAGES.roadmap.stage_probe_path_never` for a path, and SHALL write neither text of a stopped search.

#### Scenario: The command exits with code 0 and empty output
- **WHEN** the probe cites a name with no definition and a path that the staging commit lacks, and `git_result` returns `(0, "")` for each `git log -n1` command
- **THEN** the identifier line holds the text of `MESSAGES.roadmap.stage_probe_name_never` and the missing path line holds the text of `MESSAGES.roadmap.stage_probe_path_never`

### Requirement: The probe tells a stopped search from a search with no result
`_Run.newest_commit` SHALL return `None` when the `git log` command exits with a code other than 0, and SHALL return an empty text when the command exits with code 0 and finds no commit.

#### Scenario: A direct call with the two results
- **WHEN** a test calls `_Run.newest_commit` with a `git_result` double that returns `(1, "fatal: bad revision")`, and then with a double that returns `(0, "")`
- **THEN** the first call returns `None` and the second call returns `""`
