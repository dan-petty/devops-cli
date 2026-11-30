## MODIFIED Requirements

### Requirement: The template pull request adds the missing files
Row 9 SHALL write on `ci/repository-template`, in one commit, every baseline file that the default branch lacks, and every baseline file that it holds with other text and that the repository does not own. It SHALL open the draft pull request when a file needs a write. It SHALL wait for the head check runs, failing on a failed check or returning `waiting` past the timeout.

#### Scenario: A repository with its own pre-commit file
- **WHEN** the repository holds `.pre-commit-config.yaml`, which it owns, with other text and `--confirm` runs
- **THEN** no tree write holds `.pre-commit-config.yaml`, and the kept files name it

#### Scenario: Repository holds a labels file with another header
- **WHEN** the repository holds `.github/labels.yml` with another header and `--confirm` runs
- **THEN** row 9 writes `.github/labels.yml` with the rendered baseline text on `ci/repository-template` and does not name it as kept

#### Scenario: Kept file alone opens the template pull request
- **WHEN** the repository holds every template file, one that the template owns holds other text, and no template pull request is open
- **THEN** `--confirm` creates `ci/repository-template`, writes the rendered baseline text, and opens draft pull request `ci: add the files of the repository template`

#### Scenario: Checks that do not end
- **WHEN** the check runs of the head stay `in_progress` past the wait
- **THEN** row 9 is `waiting`, and rows 10 and 11 send no write

### Requirement: The OpenSpec files reach the repository in one pull request
With `--confirm`, the template pull request of row 9 SHALL carry the OpenSpec files of the template with the other template files. On `ci/repository-template`, row 9 SHALL write the rendered baseline text of each missing template file, and of each differing template file that the repository does not own. A second `--confirm` SHALL create no commit and no second pull request while that pull request is open.

#### Scenario: Both rows need files
- **WHEN** One run finds the label rule of #3742 and the `openspec` row missing
- **THEN** The command opens one pull request that holds `.github/labels.yml`, `openspec/config.yaml` and `openspec/specs/.gitkeep`

#### Scenario: A config file that already exists with other text
- **WHEN** The default branch holds `openspec/config.yaml` with other text
- **THEN** The template pull request updates `openspec/config.yaml` on `ci/repository-template` to the rendered baseline text

#### Scenario: A second confirm
- **WHEN** The user runs `--confirm` again while the template pull request is open
- **THEN** The command creates no commit and opens no second pull request

### Requirement: Write pass creates missing labels and one draft template PR without polling checks
The `onboard` row SHALL run `onboard_repository` with `confirm=True`, `only=frozenset({8, 9})`, and `wait_for_checks=False` when Labels or Template pull request has pending changes. On `ci/repository-template` it SHALL write the rendered baseline text of each missing template file, and of each differing template file that the repository does not own. It SHALL never poll `/check-runs` or commit statuses.

#### Scenario: A repository with missing labels, differing AGENTS.md, and no template PR
- **WHEN** `run_onboard_for_repo` runs over the HTTP and process fakes
- **THEN** fake GitHub receives `POST /repos/{repo}/labels` for missing labels, one `POST /repos/{repo}/pulls` with `draft: true`, writes `AGENTS.md` on `ci/repository-template` with empty `kept_files`, and sends zero requests to `/check-runs` or `/statuses`.

#### Scenario: A repository with a differing file that it owns
- **WHEN** `run_onboard_for_repo` runs against a fake repository whose default branch holds `.pre-commit-config.yaml`, which it owns, with other text, and no template PR is open
- **THEN** `ci/repository-template` holds the file of the default branch, and `kept_files` names `.pre-commit-config.yaml`

### Requirement: The command starts the merge of the template pull request
After the checks of a template pull request that adds a file pass, row 11 SHALL mark it ready with `markPullRequestReadyForReview` and merge it via the `pull-merge` route using `gh pr merge <number> --repo <repo> --auto --squash --match-head-commit <sha>`. When the head of the pull request is not the head that the checks ran on, the row SHALL be `waiting` and SHALL send no write or merge command.

#### Scenario: A pull request with nothing to wait for
- **WHEN** the checks of head `abc123` pass and `--confirm` reaches row 11
- **THEN** the row marks the pull request ready with `markPullRequestReadyForReview`, runs `gh pr merge <number> --repo <repo> --auto --squash --match-head-commit abc123`, and sends no `enablePullRequestAutoMerge` or `mergePullRequest` mutation

#### Scenario: A head that moves after its checks
- **WHEN** a commit reaches the template branch after the run reads the checks of its head
- **THEN** row 11 is `waiting`, and no `gh pr merge` command is started

#### Scenario: A plan of a repository whose checks passed
- **WHEN** `--plan` runs on a repository whose template pull request passed its checks
- **THEN** the recorded writes hold `RUN gh pr merge <number>`, and the process fake sees no `gh pr merge` call

## ADDED Requirements

### Requirement: Row 9 keeps a file that the repository owns
A file that the repository owns is a file that `_skip_if_exists` of the template names. Row 9 SHALL write it only when the default branch lacks it. When the default branch holds it, row 9 SHALL return its path as kept when it differs from the render, and SHALL restore the file of the default branch on an open template pull request that changes or deletes it.

#### Scenario: A repository that holds a version file with other text
- **WHEN** the default branch holds `version.txt` with `0.2.0`, the render holds `0.0.0`, and `--confirm` runs
- **THEN** no tree write holds `version.txt`, the default branch keeps `0.2.0` after the merge, and the kept files name `version.txt`

#### Scenario: A repository that lacks a version file
- **WHEN** the default branch holds no `version.txt` and `--confirm` runs
- **THEN** row 9 adds `version.txt` with the rendered text on `ci/repository-template`

#### Scenario: Owned files alone differ
- **WHEN** an onboarded repository differs from the render only in `.github/renovate.json`, has no open template pull request, and `--confirm` runs
- **THEN** row 9 is `present`, the kept files name `.github/renovate.json`, and the run sends no write

#### Scenario: A template pull request that changes an owned file
- **WHEN** the default branch holds `version.txt` with `0.2.0`, `ci/repository-template` holds it with `0.0.0`, and `--confirm` runs
- **THEN** row 9 records `restore version.txt`, and the branch holds `0.2.0`

#### Scenario: A template pull request that deletes an owned file
- **WHEN** the default branch holds `.pre-commit-config.yaml`, `ci/repository-template` lacks it, and `--confirm` runs
- **THEN** row 9 records `restore .pre-commit-config.yaml`, and the branch holds the file of the default branch

### Requirement: An owned path that reads as no text is held
For a file that the repository owns, row 9 SHALL take the default branch to lack it only when GitHub answers 404 for its path. A link, a folder or a file that reads as no text SHALL count as held.

#### Scenario: An owned path that reads as no text
- **WHEN** the default branch holds a folder at `version.txt` and `--confirm` runs
- **THEN** no tree write holds `version.txt`, and the kept files name it

### Requirement: Row 9 writes no empty tree
When the open template pull request needs a repair and the default branch needs no file of it, row 9 SHALL commit the tree of the head of the default branch on `ci/repository-template`, and SHALL send no tree write, because GitHub refuses a tree write with no entry.

#### Scenario: An owned file is the only difference of the template branch
- **WHEN** the default branch holds each template file, `ci/repository-template` differs from it only in a file that the repository owns, and `--confirm` runs two times
- **THEN** the first run sends no tree write and leaves the branch with the tree of the default branch, and row 9 of the second run is `present`

### Requirement: Row 11 merges no pull request that adds no file
When the default branch needs no file of an open template pull request that row 9 repairs, row 11 SHALL be `skipped` with a reason and SHALL send no write or merge command, because a merge would only add an empty commit.

#### Scenario: A pull request that adds no file
- **WHEN** `--confirm` repairs a template pull request whose files the default branch holds, and its checks pass
- **THEN** row 11 is `skipped`, and no `gh pr merge` command is started

### Requirement: Copier names the files that the repository owns
The command SHALL find the files that the repository owns with a second `copier copy` render into a folder that holds each file of the first render with a marker text, and SHALL take each path that keeps the marker. devops-cli SHALL hold no list of these files and SHALL match no pattern of `_skip_if_exists` itself.

#### Scenario: A pattern that holds an answer
- **WHEN** the program `copier` renders a local template whose `_skip_if_exists` names `version.txt` and `{{ folder }}/*.md`, with `folder` as `notes`
- **THEN** the owned files of the baseline are `version.txt` and `notes/own.md`

### Requirement: The template repository gets no template pull request
Rows 9 and 11 of `github.template_repository` SHALL be `skipped` with a reason that names the template repository, and SHALL send no write and start no `gh pr` command. The command SHALL know the repository under its configured name in any case, and under the name that GitHub gives the configured repository now. While that name cannot be read, the two rows of another repository SHALL be `not readable` and SHALL send no write.

#### Scenario: The template repository with an open template pull request
- **WHEN** `--confirm` runs on the template repository, whose files differ from the render and whose template pull request is open
- **THEN** rows 9 and 11 are `skipped`, no route of these rows runs, and row 10 runs

#### Scenario: A renamed template repository
- **WHEN** `github.template_repository` holds the old name, and `--confirm` runs on the repository under the name that GitHub gives it now
- **THEN** rows 9 and 11 are `skipped`

#### Scenario: A name that cannot be read
- **WHEN** `GET /repos/<template>` answers 500 and `--confirm` runs on another repository
- **THEN** row 9 is `not readable`, and no route of rows 9 and 11 runs

#### Scenario: The drift check of the template repository
- **WHEN** a plan of rows 0 to 11 reads an onboarded template repository whose files differ from the render
- **THEN** the drift count and the count of unread rows are 0

#### Scenario: The write pass of the Service
- **WHEN** the `onboard` row of the Service runs on the template repository, which lacks workflow labels
- **THEN** it creates the labels, row 9 is `skipped`, and it sends no tree, commit or pull request write

### Requirement: Both names of a run name the template repository
The command SHALL compare the name of the run, and the name in the answer of GitHub for that repository, with the names of the template repository.

#### Scenario: An old name of the run
- **WHEN** `--confirm` runs on an old name of the template repository, and the answer of GitHub holds the configured name
- **THEN** rows 9 and 11 are `skipped`

#### Scenario: A rename after the read of the present name
- **WHEN** the template repository gets a new name after the command read its present name, and `--confirm` runs on the configured name
- **THEN** rows 9 and 11 are `skipped`
