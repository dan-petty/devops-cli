## MODIFIED Requirements

### Requirement: The template pull request adds the missing files
Row 9 SHALL write on `ci/repository-template`, in one commit, every baseline file that the default branch lacks, and no other file. A file that the default branch holds keeps its text, also when it differs from the render, and the kept files name it. Row 9 SHALL open the draft pull request when a file needs a write. It SHALL wait for the head check runs, failing on a failed check or returning `waiting` past the timeout.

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

### Requirement: Row 9 keeps a file that the repository owns
Row 9 SHALL write a template file only when the default branch lacks it, at any path. When the default branch holds it, row 9 SHALL return its path as kept when it differs from the render, and SHALL restore the file of the default branch on an open template pull request that changes or deletes it.

#### Scenario: A repository that holds a version file with other text
- **WHEN** the default branch holds `version.txt` with `0.2.0`, the render holds `0.0.0`, and `--confirm` runs
- **THEN** no tree write holds `version.txt`, the default branch keeps `0.2.0` after the merge, and the kept files name `version.txt`

### Requirement: A path that reads as no text is held
For each template file, row 9 SHALL take the default branch to lack it only when GitHub answers 404 for its path. A link, a folder or a file that reads as no text SHALL count as held. Row 9 SHALL read each file at the head commit of the default branch that it uses as the base of its tree.

#### Scenario: A path that reads as no text
- **WHEN** the default branch holds a folder at `version.txt` or at `.github/CODEOWNERS` and `--confirm` runs
- **THEN** no tree write holds that path, and the kept files name it

### Requirement: The OpenSpec files reach the repository in one pull request
With `--confirm`, the template pull request of row 9 SHALL carry the OpenSpec files of the template with the other template files. On `ci/repository-template`, row 9 SHALL write the rendered baseline text of each missing template file. A second `--confirm` SHALL create no commit and no second pull request while that pull request is open.

#### Scenario: Both rows need files
- **WHEN** One run finds the label rule of #3742 and the `openspec` row missing
- **THEN** The command opens one pull request that holds `.github/labels.yml`, `openspec/config.yaml` and `openspec/specs/.gitkeep`

#### Scenario: A config file that already exists with other text
- **WHEN** The default branch holds `openspec/config.yaml` with other text
- **THEN** The template pull request writes no `openspec/config.yaml`, and the branch keeps the text of the default branch

#### Scenario: A second confirm
- **WHEN** The user runs `--confirm` again while the template pull request is open
- **THEN** The command creates no commit and opens no second pull request

### Requirement: Write pass creates missing labels and one draft template PR without polling checks
The `onboard` row SHALL run `onboard_repository` with `confirm=True`, `only=frozenset({8, 9})`, and `wait_for_checks=False` when Labels or Template pull request has pending changes. On `ci/repository-template` it SHALL write the rendered baseline text of each missing template file only. It SHALL never poll `/check-runs` or commit statuses.

#### Scenario: A repository with missing labels, differing AGENTS.md, and no template PR
- **WHEN** `run_onboard_for_repo` runs over the HTTP and process fakes
- **THEN** fake GitHub receives `POST /repos/{repo}/labels` for missing labels, one `POST /repos/{repo}/pulls` with `draft: true`, no tree entry for `AGENTS.md`, and zero requests to `/check-runs` or `/statuses`, and `kept_files` names `AGENTS.md`

#### Scenario: A repository with a differing file that it owns
- **WHEN** `run_onboard_for_repo` runs against a fake repository whose default branch holds `.pre-commit-config.yaml`, which it owns, with other text, and no template PR is open
- **THEN** `ci/repository-template` holds the file of the default branch, and `kept_files` names `.pre-commit-config.yaml`

## ADDED Requirements

### Requirement: The template branch is the default head plus one commit
Each commit that row 9 writes to `ci/repository-template` SHALL have the head of the default branch as its only parent, and the branch SHALL move to it with a forced update, so the pull request holds the template files only. Row 9 SHALL send no write while each file that the open pull request changes since its merge base with the default branch is a file that the default branch lacks and the branch holds with the rendered text. A new commit on the default branch alone SHALL give no write.

#### Scenario: The default branch moves and the template changes
- **WHEN** a template pull request is open, a commit that touches no template file reaches the default branch, the branch lacks one file that the default branch lacks, and `--confirm` runs
- **THEN** the new head of `ci/repository-template` has the head of the default branch as its parent, and the files of the pull request are the template files

#### Scenario: The default branch moves alone
- **WHEN** a template pull request is open, a commit that touches no template file reaches the default branch, and `--confirm` runs
- **THEN** the run sends no write and the branch keeps its head

## REMOVED Requirements

### Requirement: Clean Copier update after onboarding replaces kept files
**Reason**: Row 9 no longer writes the rendered text over a file that the repository holds with other text (#8334), so no onboarding leaves a file whose text `copier update` would merge as a stale render.
**Migration**: Renovate brings each new tag of the template with `copier update`, a 3-way merge that keeps the local text of the repository and leaves inline conflict markers where the template changes the same lines.

### Requirement: Copier names the files that the repository owns
**Reason**: Row 9 holds each path that GitHub answers for (#8334), so no second `copier copy` render finds the files of `_skip_if_exists`.
**Migration**: None. The baseline holds each rendered file and the run renders one time.
