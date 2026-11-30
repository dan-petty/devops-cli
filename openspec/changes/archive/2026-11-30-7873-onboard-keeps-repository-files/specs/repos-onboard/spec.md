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

## ADDED Requirements

### Requirement: Row 9 keeps a file that the repository owns
A file that the repository owns is a file that `_skip_if_exists` of the template names. Row 9 SHALL write it only when the default branch lacks it. When the default branch holds it, row 9 SHALL return its path as kept when it differs from the render, and SHALL restore the text of the default branch on an open template pull request that holds another text.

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
