# Spec Delta

## MODIFIED Requirements

### Requirement: The template pull request adds the missing files
Row 9 SHALL write on `ci/repository-template`, in one commit, every baseline file that the default branch lacks, and no other file. A file that the default branch holds keeps its text, also when it differs from the render, and the kept files name it. It SHALL open the draft pull request when a file needs a write, send no write while the files of the open template pull request equal the files that the repository lacks, and wait for the check runs of the current head for at most 15 minutes.

#### Scenario: A repository with its own pre-commit file
- **WHEN** the repository holds `.pre-commit-config.yaml`, which it owns, with other text and `--confirm` runs
- **THEN** no tree write holds `.pre-commit-config.yaml`, and the kept files name it

#### Scenario: Repository holds a labels file with another header
- **WHEN** the repository holds `.github/labels.yml` with another header, lacks `.copier-answers.yml`, and `--confirm` runs
- **THEN** row 9 writes `.copier-answers.yml`, the branch keeps the text of `.github/labels.yml` of the default branch, and the kept files name it

#### Scenario: Kept file alone opens the template pull request
- **WHEN** the repository holds every template file, one of them holds other text, and no template pull request is open
- **THEN** row 9 is `present`, the kept files name that file, and the run sends no write and opens no pull request: a file that the repository holds is no reason for a pull request

#### Scenario: Files that the repository owns
- **WHEN** the repository holds its own `AGENTS.md`, `.github/CODEOWNERS` and `openspec/config.yaml`, each with other text than the render, and `--confirm` runs
- **THEN** row 9 is `present`, the run sends no write and opens no pull request, and each file keeps its text

#### Scenario: Checks that do not end
- **WHEN** the check runs of the head stay `in_progress` past the wait
- **THEN** row 9 is `waiting`, and rows 10 and 11 send no write

#### Scenario: Matching open template pull request
- **WHEN** `--confirm --only 9,10,11` runs a second time on the template pull request that the first run opened, its files equal the files that the repository lacks, and its checks passed
- **THEN** the run sends no write, row 9 reports the passed checks, row 10 reads them, and row 11 marks the pull request ready and starts its merge

#### Scenario: One commit for a real file difference
- **WHEN** the open template pull request lacks one rendered file that the repository lacks, and `--confirm --only 9` runs
- **THEN** row 9 writes one commit with that file, and a second `--confirm --only 9` with the same files writes no commit

#### Scenario: Answer source changes from default to repository
- **WHEN** the answers of the render change their source from `default` to `repository` and render the same file bytes
- **THEN** the run sends no write and row 9 reports no template change

#### Scenario: Checks of the current head pass during the wait
- **WHEN** the check runs of the current head are pending, row 9 polls them, and they pass while a test advances the clock
- **THEN** row 9 gives the passed check runs to row 10, and row 10 and row 11 send their writes

#### Scenario: A failed check on the current head
- **WHEN** a check run of the current head ended with conclusion `failure` and row 9 reads it
- **THEN** row 9 is `failed` and rows 10 and 11 send no write

### Requirement: Row 9 compares the template files with one tree read
Row 9 of `devops repos onboard` SHALL compare the rendered template files with one recursive tree read of the commit that it compares. It SHALL take a file as unchanged when the object ID of the path equals the Git blob ID of the rendered text in the object format of the repository: SHA-1 with 40 hexadecimal characters, or SHA-256 with 64. It SHALL read a path on its own only when the tree does not name the path and GitHub cut the tree or answered 404 for it.

#### Scenario: A plan of an onboarded repository
- **WHEN** an agent plans a repository whose `AGENTS.md` differs from the render and that lacks `CLAUDE.md`
- **THEN** row 9 sends one tree read, names `add CLAUDE.md`, and reports `AGENTS.md` as kept

#### Scenario: A cut tree
- **WHEN** GitHub cuts the tree and it does not name a template file that the repository holds
- **THEN** row 9 reads that path and does not name it as missing

#### Scenario: SHA-256 repository holds the rendered file on the open template pull request
- **WHEN** the repository has the `sha256` object format, its open template pull request holds each rendered file with the 64-character SHA-256 blob ID, its checks passed, and `--confirm --only 9,10,11` runs
- **THEN** row 9 reports no change, writes no commit, keeps the head of the pull request, and returns the passed check runs to row 10

#### Scenario: SHA-256 file of the default branch equals the render
- **WHEN** the repository has the `sha256` object format and its default branch holds a template file whose tree entry is the 64-character SHA-256 blob ID of the render, and `--confirm` runs
- **THEN** row 9 counts the file as held, names no kept file, and writes no file for it

## ADDED Requirements

### Requirement: Row 9 hashes a rendered file with the object format of the repository
Row 9 SHALL compute the Git blob ID of a rendered file with the object format of the target repository, read from the object IDs of the tree of the commit that it compares. SHA-1 SHALL give a 40-character ID, and SHA-256 SHALL give a 64-character ID. Row 9 SHALL NOT hash a file of a SHA-256 repository with SHA-1.

#### Scenario: SHA-256 repository holds the render on the template pull request
- **WHEN** a test sets the repository of the fake GitHub to the `sha256` object format, its open template pull request holds the rendered files with their 64-character SHA-256 blob IDs, its checks passed, and `--confirm --only 9,10,11` runs
- **THEN** row 9 reports no template change, sends no tree, commit or branch write, and the head of `ci/repository-template` does not move

#### Scenario: SHA-256 repository holds other text
- **WHEN** a test sets the repository of the fake GitHub to the `sha256` object format, the open template pull request holds other text at a rendered path, and `--confirm --only 9` runs
- **THEN** row 9 lists that path as different and writes one commit with the rendered text

#### Scenario: SHA-256 wait for the checks of the current head
- **WHEN** a test sets the repository of the fake GitHub to the `sha256` object format, the check runs of the current head stay pending, and the test advances the clock
- **THEN** row 9 polls the checks of the current head, stays `waiting` until 15 minutes pass, and sends no commit
