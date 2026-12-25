# devcontainer-agent-state-backup Specification

## Purpose

How `devops devcontainer backup-state` and `restore-state` keep the agent state in an encrypted restic repository, and how a container start makes one backup a day.

## Requirements

### Requirement: A snapshot holds the archive of an export
`devops devcontainer backup-state` SHALL run `restic backup --stdin-from-command` with the program `devops devcontainer export-state -` for the workspace folder, on the repository of `devcontainer.backup_repository`. `restore-state` SHALL import the newest snapshot, with the options `--map` and `--workspace` of `import-state`.

#### Scenario: A new checkout path
- **WHEN** a test runs `backup-state --init`, and then `restore-state --map <old>=<new>` with a new home folder
- **THEN** the notes are in the memory folder of the new path
- **AND** the workspace folder holds the workspace files

### Requirement: Only the environment of restic holds the credentials
The commands SHALL read the repository password and the S3 key as the credentials `devcontainer.backup_password`, `devcontainer.backup_access_key_id` and `devcontainer.backup_secret_access_key`. They SHALL give them to restic only in its environment. No argument, output, log or span SHALL hold one of them.

#### Scenario: An S3 repository
- **WHEN** a test runs `backup-state` with a repository that starts with `s3:`
- **THEN** the environment of restic holds the three values
- **AND** the arguments, the output, the log and the spans hold none of them

#### Scenario: A missing credential
- **WHEN** the S3 key has no value
- **THEN** the command exits 1, names the key of the credential and starts no restic

### Requirement: A failed backup says why
`backup-state` and `restore-state` SHALL exit 1 with a reason when restic is not installed, fails, or gives no answer in 300 seconds. Only `--init` SHALL make a repository.

#### Scenario: No repository
- **WHEN** restic exits with code 10
- **THEN** the command exits 1 and names `backup-state --init`

#### Scenario: No restic
- **WHEN** PATH holds no restic
- **THEN** the command exits 1 with an install hint

### Requirement: A container start makes one backup a day
`devops devcontainer post-start` SHALL start one detached `backup-state --daily` when the last backup or restore of the workspace is older than one day. It SHALL NOT wait for the backup. It SHALL do nothing with no repository in the settings. `backup-state --daily` SHALL make no snapshot when the last one is less than one day old.

#### Scenario: Two starts on one day
- **WHEN** a test runs `post-start` two times on the day of a backup
- **THEN** no run starts a backup

#### Scenario: The next day
- **WHEN** a test runs `post-start` more than one day after the last backup
- **THEN** it starts one detached backup

### Requirement: The first backup is a step of a person
`post-start` and `unlock-keyring` SHALL start no backup of a workspace before its first `backup-state` or `restore-state` from the same home folder. `post-start` SHALL then give one warning that names the two commands.

#### Scenario: A new workstation
- **WHEN** the settings hold a repository and no backup of the workspace ran
- **THEN** `post-start` starts no backup and gives one warning

#### Scenario: A new home folder
- **WHEN** the home folder is lost after a backup and the workspace folder stays
- **THEN** `post-start` starts no backup and gives one warning

### Requirement: A daily backup keeps what the newest snapshot holds
`backup-state --daily` SHALL make no snapshot and SHALL exit 1 when the state has no file of a row that the last backup or restore held. The fault SHALL name each such row. `backup-state` without `--daily` SHALL make the snapshot.

#### Scenario: A lost workspace folder
- **WHEN** the files of the workspace folder are gone after a backup
- **THEN** the daily backup makes no snapshot, and the next `post-start` names the files

### Requirement: A start warns about the last failed backup
A backup SHALL record its fault, also when it stops before its end. The next `post-start` SHALL give one warning with the fault, and SHALL NOT fail.

#### Scenario: A store that does not answer
- **WHEN** restic gives no answer in 300 seconds
- **THEN** the next `post-start` exits 0, gives one warning and starts a backup

### Requirement: A due backup waits for the keyring
When the login keyring is locked, `post-start` SHALL start no backup and SHALL say so. `devops devcontainer unlock-keyring` SHALL start the due backup.

#### Scenario: A new container
- **WHEN** the keyring is locked at `post-start` and a person then unlocks it
- **THEN** only the unlock starts a backup
