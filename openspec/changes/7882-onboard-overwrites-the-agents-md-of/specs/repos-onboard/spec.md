## MODIFIED Requirements

### Requirement: The template pull request adds the missing files
Row 9 SHALL write on `ci/repository-template`, in one commit, every baseline file that the default branch lacks, and every baseline file that it holds with other text and that the repository does not own. An agent file that the default branch holds SHALL stay as it is. It SHALL open the draft pull request when a file needs a write. It SHALL wait for the head check runs, failing on a failed check or returning `waiting` past the timeout.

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
- **WHEN** the check runs of the head do not finish before the wait ends
- **THEN** row 9 is `waiting`, and rows 10 and 11 send no write

### Requirement: Write pass creates missing labels and one draft template PR without polling checks
The `onboard` row SHALL run `onboard_repository` with `confirm=True`, `only=frozenset({8, 9})`, and `wait_for_checks=False` when Labels or Template pull request has pending changes. On `ci/repository-template` it SHALL write the rendered baseline text of each missing template file, and of each differing template file that the repository does not own. An agent file that the default branch holds SHALL stay as it is. It SHALL never poll `/check-runs` or commit statuses.

#### Scenario: A repository with missing labels, differing AGENTS.md, and no template PR
- **WHEN** `run_onboard_for_repo` runs over the HTTP and process fakes, and the default branch holds `AGENTS.md` with other text and no `openspec/config.yaml`
- **THEN** fake GitHub receives `POST /repos/{repo}/labels` for missing labels, one `POST /repos/{repo}/pulls` with `draft: true`, writes no `AGENTS.md` on `ci/repository-template` and names it in `kept_files`, and sends zero requests to `/check-runs` or `/statuses`.

#### Scenario: A repository with a differing file that it owns
- **WHEN** `run_onboard_for_repo` runs against a fake repository whose default branch holds `.pre-commit-config.yaml`, which it owns, with other text, and no template PR is open
- **THEN** `ci/repository-template` holds the file of the default branch, and `kept_files` names `.pre-commit-config.yaml`

## ADDED Requirements

### Requirement: Row 9 keeps the agent file of a repository
An agent file is one of the four files that `devops ai agents --template` writes: `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` and `.github/copilot-instructions.md`. Row 9 SHALL write an agent file only when the default branch lacks that file. When the default branch holds it with other text, row 9 SHALL list it as kept, and SHALL restore the file of the default branch on an open template pull request that changes or deletes it.

#### Scenario: A repository holds its own AGENTS.md
- **WHEN** a `--confirm` run of row 9 meets a default branch whose `AGENTS.md` holds other text than the render, with a section `## Merge a pull request`
- **THEN** no tree write holds `AGENTS.md`, the kept files name it, and the `AGENTS.md` of the default branch keeps that section

#### Scenario: A repository holds no AGENTS.md
- **WHEN** a `--confirm` run of row 9 meets a default branch that holds no `AGENTS.md`
- **THEN** row 9 adds `AGENTS.md` with the rendered text on `ci/repository-template`
