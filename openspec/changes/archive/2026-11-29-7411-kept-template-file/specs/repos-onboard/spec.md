## MODIFIED Requirements

### Requirement: The template pull request adds the missing files
Row 9 SHALL write every baseline file that the default branch lacks or holds with other text on `ci/repository-template` in one commit, open the draft pull request whenever any file is missing or differs, and return no kept file path (`()`). It SHALL wait for the head check runs, failing on a failed check or returning `waiting` past the timeout.

#### Scenario: A repository with its own pre-commit file
- **WHEN** the repository holds `.pre-commit-config.yaml` with other text and `--confirm` runs
- **THEN** the tree of the commit writes the rendered baseline `.pre-commit-config.yaml` over that file, and the row returns no kept file path

#### Scenario: Repository holds a labels file with another header
- **WHEN** the repository holds `.github/labels.yml` with another header and `--confirm` runs
- **THEN** row 9 writes `.github/labels.yml` with the rendered baseline text on `ci/repository-template` and returns no kept file path

#### Scenario: Kept file alone opens the template pull request
- **WHEN** the repository holds every template file with other text, lacks no template file, and has no open template pull request
- **THEN** `--confirm` creates `ci/repository-template`, writes the rendered baseline files, and opens draft pull request `ci: add the files of the repository template`

#### Scenario: Checks that do not end
- **WHEN** the check runs of the head stay `in_progress` past the wait
- **THEN** row 9 is `waiting`, and rows 10 and 11 send no write

### Requirement: The OpenSpec files reach the repository in one pull request
With `--confirm`, the template pull request of row 9 SHALL carry the OpenSpec files of the template with the other template files, writing rendered baseline text over any differing file on `ci/repository-template`. A second `--confirm` SHALL create no commit and no second pull request while that pull request is open.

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
The `onboard` row SHALL run `onboard_repository` with `confirm=True`, `only=frozenset({8, 9})`, and `wait_for_checks=False` when Labels or Template pull request has pending changes, writing rendered baseline text for missing and differing template files on `ci/repository-template` and never polling `/check-runs` or commit statuses.

#### Scenario: A repository with missing labels, differing AGENTS.md, and no template PR
- **WHEN** `run_onboard_for_repo` runs over the HTTP and process fakes
- **THEN** fake GitHub receives `POST /repos/{repo}/labels` for missing labels, one `POST /repos/{repo}/pulls` with `draft: true`, writes `AGENTS.md` on `ci/repository-template` with empty `kept_files`, and sends zero requests to `/check-runs` or `/statuses`.

## ADDED Requirements

### Requirement: Clean Copier update after onboarding replaces kept files
After the template pull request merges, running `copier update --skip-answered --defaults --vcs-ref <next-tag> --conflict inline` on a repository that previously held `.github/labels.yml` with other text SHALL leave no unmerged paths and no conflict markers in `.github/labels.yml`.

#### Scenario: Copier update of a repository that held its own labels header
- **WHEN** onboarding writes rendered v1 files (`.github/labels.yml` and `.copier-answers.yml`) and `copier update` advances to template tag `v2.0.0`
- **THEN** `git status --porcelain` lists no unmerged path and `.github/labels.yml` contains no `<<<<<<<`, `=======`, or `>>>>>>>` markers
