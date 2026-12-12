# repos-onboard/service Specification

## Purpose
How the Service `onboard` lane checks managed repositories, maintains idempotent onboarding issues, and runs template pull request updates (#7413, #8221, #8262).

## Requirements

### Requirement: Onboard row runs for each managed repository
The Service SHALL provide an `onboard` row on `STATUS_LANE_ROWS` (`needs_clone=False`) that runs `service_onboard` for a managed repository, and `run_onboard_managed_repos` SHALL run the check pass once for each repository in `service.repos`.

#### Scenario: A round with two managed repositories
- **WHEN** `run_onboard_managed_repos` runs with `service.repos` set to two repositories over the HTTP and process fakes
- **THEN** it runs once per repository and returns one `OnboardServiceResult` for each repository.

### Requirement: Check pass reports missing project files without modifying settings
The `onboard` row SHALL run the read-only check pass of `onboard_repository` (`confirm=False`, `wait_for_checks=False`) and record missing dependencies such as `openspec/config.yaml` without sending any `PATCH /repos/{repo}`, ruleset write, or merge mutation.

#### Scenario: A default branch with no openspec/config.yaml
- **WHEN** `run_onboard_for_repo` runs against a fake repository whose default branch lacks `openspec/config.yaml` and whose baseline settings and ruleset differ
- **THEN** the result lists `openspec/config.yaml` as a missing dependency and sends zero `PATCH /repos/{repo}`, ruleset, or merge requests.

### Requirement: Write pass creates missing labels and one draft template PR without polling checks
The `onboard` row SHALL run `onboard_repository` with `confirm=True`, `only=frozenset({8, 9})`, and `wait_for_checks=False` when Labels or Template pull request has pending changes. On `ci/repository-template` it SHALL write the rendered baseline text of each missing template file only. It SHALL never poll `/check-runs` or commit statuses.

#### Scenario: A repository with missing labels, differing AGENTS.md, and no template PR
- **WHEN** `run_onboard_for_repo` runs over the HTTP and process fakes
- **THEN** fake GitHub receives `POST /repos/{repo}/labels` for missing labels, one `POST /repos/{repo}/pulls` with `draft: true`, no tree entry for `AGENTS.md`, and zero requests to `/check-runs` or `/statuses`, and `kept_files` names `AGENTS.md`

#### Scenario: A repository with a differing file that it owns
- **WHEN** `run_onboard_for_repo` runs against a fake repository whose default branch holds `.pre-commit-config.yaml`, which it owns, with other text, and no template PR is open
- **THEN** `ci/repository-template` holds the file of the default branch, and `kept_files` names `.pre-commit-config.yaml`

### Requirement: Marker-identified onboarding issue is idempotent and redacted
When missing dependencies or person steps remain, the `onboard` row SHALL keep one open issue with `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`. It SHALL compare its rendered text with the body up to the first job block, without the record, and write only if they differ. A write SHALL replace that text and keep the job blocks and the record. The row SHALL send zero writes when every row is present and no marked issue is open, keep `not readable` rows non-failing, and redact secrets with `mask_secrets`.

#### Scenario: Idempotent second round and updated round
- **WHEN** `run_onboard_for_repo` runs on an un-onboarded repo, runs a second time unchanged, and then runs after the repository's missing rows change
- **THEN** round 1 creates 1 issue via `POST /repos/{repo}/issues`, round 2 sends zero write requests, and round 3 sends 1 `PATCH /repos/{repo}/issues/{number}` with zero second `POST /repos/{repo}/issues`.

#### Scenario: Unreadable baseline due to missing copier binary
- **WHEN** `copier` is unavailable on `PATH` during `run_onboard_for_repo`
- **THEN** no exception fails the row, no label or PR write is sent, and the onboarding issue lists the `not readable` status and `uv tool install copier` person step without secret values.

#### Scenario: An unchanged round after other jobs wrote in the issue
- **WHEN** the onboarding issue of the fake repository holds the text of the row and a roadmap record, with or without a section of refine, and `run_onboard_for_repo` runs with no change of the repository
- **THEN** the round sends zero write requests.

#### Scenario: A changed round keeps the section of refine and the record
- **WHEN** the onboarding issue of the fake repository holds an old text of the row and a roadmap record, with or without a section of refine, and `run_onboard_for_repo` runs after the missing rows of the repository change
- **THEN** the round sends 1 `PATCH /repos/{repo}/issues/{number}`, and the body holds the new text of the row once, the roadmap record once, and the section of refine once when the issue held one.

### Requirement: Row 10 reports required check entry differences
When `required_status_checks` check `context` names match the live ruleset with no dropped checks but entries differ on sub-fields or contain duplicate live entries, row 10 SHALL emit concise entry change lines instead of dumping the full `rules` list.

#### Scenario: Required check entry differs on integration_id
- **WHEN** the live `required_status_checks` rule holds the same check `context` names as the desired rule without `integration_id` while the desired entry specifies `integration_id`
- **THEN** row 10 emits a concise change line naming the differing check `context` and `integration_id` instead of dumping the full `rules` list

#### Scenario: Live ruleset holds duplicate required check entries
- **WHEN** the live `required_status_checks` rule holds duplicate entries for a required check `context`
- **THEN** row 10 emits a concise change line naming duplicate entry removal for that `context` instead of dumping the full `rules` list

### Requirement: Row 9 evaluates the latest run of each check
When the head of the template pull request holds multiple check runs for the same check, `_read_checks` SHALL keep only the latest run of each check (`latest_run_of_each_check`) when deciding `ended`, `passed`, `successful`, `skipped`, and `failed`.

#### Scenario: Newer success replaces an older cancelled run
- **WHEN** the head commit holds an older completed check run with conclusion `cancelled` and a newer completed run of the same check with conclusion `success`
- **THEN** row 9 treats the check as passed and lets rows 10 and 11 continue

#### Scenario: Newer failure replaces an older passed run
- **WHEN** the head commit holds an older completed check run with conclusion `success` and a newer completed run of the same check with conclusion `failure`
- **THEN** row 9 fails and names the check as failed

### Requirement: Wait for and read template PR checks with gh
Row 9 SHALL wait on confirmed runs with `gh pr checks <number> --repo <repo> --watch --interval 15` (timeout `_CHECKS_WAIT_SECONDS`) and read all checks with `gh pr checks <number> --repo <repo> --json name,state,bucket,workflow,link` without `--required`.

#### Scenario: A confirmed run waits and reads every check
- **WHEN** `gh pr checks <number> --repo <repo> --watch --interval 15` exits 0 and `gh pr checks --json` returns checks
- **THEN** the recorded processes contain the `--watch` call followed by the `--json` call

#### Scenario: A non-required check fails
- **WHEN** `gh pr checks --json` reports `Trivy` with bucket `fail`
- **THEN** row 9 is `failed` naming `Trivy` and no `gh pr merge` call starts

#### Scenario: Watch timeout or pending or no checks leaves row 9 waiting
- **WHEN** `gh pr checks --watch` exits 124, or `--json` returns bucket `pending`, or `--json` exits 1 with `no checks reported`
- **THEN** row 9 is `waiting` and no `gh pr merge` call starts

#### Scenario: Successful and skipped names reach row 10
- **WHEN** `gh pr checks --json` lists `K8s` with state `SKIPPED` and `Lint` with state `SUCCESS` under `--confirm`
- **THEN** the ruleset of row 10 requires `Lint` and not `K8s`

### Requirement: Legacy poll helpers and GraphQL merge mutations are removed
`src/devops_cli/github/onboard/template_pr.py` SHALL remove `_read_checks`, `_wait_for_checks`, `_AUTO_MERGE_MUTATION`, `_MERGE_MUTATION`, `_MERGE_STATE_QUERY`, and `_MERGEABLE_NOW`, and `ROUTES` in `src/devops_cli/github/onboard/routes.py` SHALL hold `pull-merge` and no `enablePullRequestAutoMerge` or `mergePullRequest` route while keeping `pull-ready`.

#### Scenario: Legacy names and routes are absent
- **WHEN** a test inspects `template_pr` and `ROUTES`
- **THEN** none of the removed symbols exist, `pull-merge` is in `ROUTES`, and `pull-ready` names `markPullRequestReadyForReview`

### Requirement: Unavailable security toggles report not available
Row 3 SHALL treat HTTP `403` and `404` responses on `empty_answer=False` toggles (`private_vulnerability_reporting` and `immutable_releases`) as `not available on this plan` instead of `pending` drift, while continuing to treat `404` on `vulnerability_alerts` (`empty_answer=True`) as disabled.

#### Scenario: Private vulnerability reporting returns 404 while other settings match
- **WHEN** the fake GitHub returns `404` for `private-vulnerability-reporting` and matching states for the other row 3 settings on an onboarded repository
- **THEN** row 3 is `present` with reason `not available on this plan: private_vulnerability_reporting`, sends no `PUT` to `private-vulnerability-reporting`, and the drift count is 0

#### Scenario: Vulnerability alerts returns 404 when disabled
- **WHEN** the fake GitHub returns `404` for `vulnerability-alerts` and `--plan` runs
- **THEN** row 3 is `pending` with change `vulnerability_alerts: true`

### Requirement: Row 9 keeps a file that the repository owns
Row 9 SHALL write a template file only when the default branch lacks it, at any path. When the default branch holds it, row 9 SHALL return its path as kept when it differs from the render, and SHALL restore the file of the default branch on an open template pull request that changes or deletes it.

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

### Requirement: A path that reads as no text is held
For each template file, row 9 SHALL take the default branch to lack it only when GitHub answers 404 for its path. A link, a folder or a file that reads as no text SHALL count as held. Row 9 SHALL read each file at the head commit of the default branch that it uses as the base of its tree.

#### Scenario: A path that reads as no text
- **WHEN** the default branch holds a folder at `version.txt` or at `.github/CODEOWNERS` and `--confirm` runs
- **THEN** no tree write holds that path, and the kept files name it

### Requirement: Row 9 writes no empty tree
When the open template pull request needs a repair and the default branch needs no file of it, row 9 SHALL commit the tree of the head of the default branch on `ci/repository-template`, and SHALL send no tree write, because GitHub refuses a tree write with no entry.

#### Scenario: An owned file is the only difference of the template branch
- **WHEN** the default branch holds each template file, `ci/repository-template` differs from it only in a file that the repository owns, and `--confirm` runs two times
- **THEN** the first run sends no tree write and leaves the branch with the tree of the default branch, and row 9 of the second run is `present`

### Requirement: Row 11 merges no pull request that adds no file
When the default branch needs no file of an open template pull request that row 9 repairs, row 9 SHALL close that pull request and row 11 SHALL be `skipped` with a reason and SHALL send no write or merge command, because a merge would only add an empty commit.

#### Scenario: A pull request that adds no file
- **WHEN** `--confirm` repairs a template pull request whose files the default branch holds, or finds an open template pull request that changes no file
- **THEN** row 9 closes the pull request, and row 11 is `skipped` with no `gh pr merge` command started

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

### Requirement: Row 13 reads the rendered Service list
Row 13 SHALL decide `present` from the rendered `devops-cli-config-overrides` ConfigMap of the environment tree, not from `service.repos` alone, and SHALL accept `--k8s-dir` on `devops repos onboard` alongside `infra.repos` and the repository profile.

#### Scenario: Local list holds but rendered list lacks
- **WHEN** local `service.repos` holds the repository and the rendered `devops-cli-config-overrides` ConfigMap of the environment tree does not hold it during `--plan`
- **THEN** `service_row` returns `RowState.PENDING` with a change line that names `devops-cli-config-overrides`

### Requirement: Row 13 reports present only when both lists hold
Row 13 SHALL return `present` only when local `service.repos` and the rendered `devops-cli-config-overrides` ConfigMap both hold the repository.

#### Scenario: Both lists hold the repository
- **WHEN** local `service.repos` and the rendered `devops-cli-config-overrides` ConfigMap both hold the repository
- **THEN** `service_row` returns `RowState.PRESENT` with no changes and no person step

### Requirement: Row 13 gives a person step for the overrides file
Row 13 MUST name `devops-cli-config-overrides` in a person step when local `service.repos` holds the repository, the rendered ConfigMap lacks it, and `--confirm` runs, and SHALL run no deploy command.

#### Scenario: Confirm with missing rendered entry
- **WHEN** `service_row` runs with `writer.confirm=True`, local `service.repos` holding the repository, and an environment tree whose rendered ConfigMap lacks it
- **THEN** row 13 returns `RowState.PERSON` with a step naming `devops-cli-config-overrides` and runs no `push-secrets` or `deploy-stack`

### Requirement: Row 13 does not report present without the rendered list
Row 13 MUST NOT return `present` when it cannot read an environment tree or the rendered `devops-cli-config-overrides` ConfigMap.

#### Scenario: No environment tree
- **WHEN** local `service.repos` holds the repository and no environment tree or rendered `devops-cli-config-overrides` ConfigMap can be read
- **THEN** `service_row` returns `RowState.PERSON` with a step naming `infra.repos` or `--k8s-dir`

### Requirement: Onboard document names the deployed Service list
The row 13 section of `docs/repos/onboard.md` SHALL name the rendered `devops-cli-config-overrides` ConfigMap of the rendered environment tree as the list that row 13 reads.

#### Scenario: Docs inventory check
- **WHEN** a test reads the row 13 text of `docs/repos/onboard.md`
- **THEN** the text names `devops-cli-config-overrides` and the rendered environment tree

### Requirement: The webhook URL step changes no config file
When `service.webhook_url` holds its default, the step of row 12 SHALL name the Service overrides of the environment repository and the variable `DEVOPS_CLI_SERVICE_WEBHOOK_URL`. It SHALL NOT name `devops config set`, because an agent does the step and never changes the config file.

#### Scenario: A plan with the default webhook URL
- **WHEN** a test in `tests/commands/test_repos_onboard.py` runs `devops repos onboard --all --plan` over the fake GitHub API with `service.webhook_url` at its default value
- **THEN** row 12 holds the state `person`, its step names `service.webhook_url` and the variable of the setting, it names no `devops config set`, and the fake records no request to a hooks route

### Requirement: The template branch is the default head plus one commit
Each commit that row 9 writes to `ci/repository-template` SHALL have the head of the default branch as its only parent, and the branch SHALL move to it with a forced update, so the pull request holds the template files only. Row 9 SHALL send no write while each file that the open pull request changes since its merge base with the default branch is a file that the default branch lacks and the branch holds with the rendered text. A new commit on the default branch alone SHALL give no write.

#### Scenario: The default branch moves and the template changes
- **WHEN** a template pull request is open, a commit that touches no template file reaches the default branch, the branch lacks one file that the default branch lacks, and `--confirm` runs
- **THEN** the new head of `ci/repository-template` has the head of the default branch as its parent, and the files of the pull request are the template files

#### Scenario: The default branch moves alone
- **WHEN** a template pull request is open, a commit that touches no template file reaches the default branch, and `--confirm` runs
- **THEN** the run sends no write and the branch keeps its head

### Requirement: A round with no actionable row closes the marked issue
When a round finds no actionable row and no person step, and one open issue of the repository holds `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`, the `onboard` row SHALL post one comment on that issue and then close it with the state reason `completed`.

#### Scenario: A clean round closes the open issue
- **WHEN** a test in `tests/github/onboard/test_service_onboard.py` runs `run_onboard_for_repo` over the fake GitHub for a repository whose checked rows are all `present` and whose open onboarding issue holds the marker
- **THEN** the fake records one `PATCH /repos/{repo}/issues/{number}` whose body holds `state: closed` and `state_reason: completed`, and the result holds the number of that issue and the action `closed`

#### Scenario: The comment comes before the close
- **WHEN** the round closes the open onboarding issue
- **THEN** the fake records one `POST /repos/{repo}/issues/{number}/comments` with the body `The Service onboarding round found no missing row and no person step.` before the close `PATCH`, and no other comment request

#### Scenario: The round after the close sends no write
- **WHEN** the round that closed the issue runs again over the fake GitHub and no row is actionable
- **THEN** the fake records no `PATCH` and no `POST` on an issue route, the result holds `issue_number` `None` and `issue_action` `none`, and the issue stays closed with its one comment

#### Scenario: An actionable row keeps the issue open
- **WHEN** the round finds a missing dependency and the open onboarding issue holds the marker
- **THEN** the round sends one `PATCH` of the issue body, no comment and no `state: closed`, and the issue stays open

#### Scenario: A person step keeps the issue open
- **WHEN** a test in `tests/github/onboard/test_service_onboard.py` runs a round that finds a person step and an open onboarding issue that holds the marker
- **THEN** no request body holds `state: closed`, and the issue stays open

#### Scenario: An open issue without the marker stays open
- **WHEN** the only open issue of the repository holds no marker and the round finds no actionable row and no person step
- **THEN** the fake records no `PATCH` and no comment `POST` on that issue, and the issue stays open

### Requirement: No second write after an open fence
The onboard job SHALL close an open fence in the rendered report before it compares the report with the text of the issue.

#### Scenario: Open fence with a record
- **WHEN** The rendered report leaves a fenced code block open and the issue body holds a record.
- **THEN** A second round with the same report sends no `PATCH` request to the issue.

### Requirement: A record mark set after the listing survives
The onboard job MUST keep a record mark that another writer sets after the listing and before the write.

#### Scenario: Mark set between the listing and the write
- **WHEN** Another writer adds a record mark to the issue after `_find_open_onboarding_issue` lists it and before the job writes a changed report.
- **THEN** The body of the `PATCH` request holds the mark.

### Requirement: Person text below the report survives a changed report
The onboard job MUST keep the text after the end marker of its report.

#### Scenario: Person line between the report and the first job block
- **WHEN** The issue body holds the previous report, its end marker, a person line and a job block, and the next round renders a changed report.
- **THEN** The body of the `PATCH` request holds the person line between the new report and the job block.

### Requirement: An open issue without the end marker migrates
The onboard job SHALL add the end marker to an open issue that has none.

#### Scenario: Migration of an open issue
- **WHEN** The issue body holds the report and a job block and no end marker, and the job writes a changed report.
- **THEN** The body of the `PATCH` request holds the end marker after the report.

### Requirement: Row 9 closes a template pull request with no file difference
Row 9 SHALL close the open template pull request with `PATCH /repos/{repo}/pulls/{number}` (`{"state": "closed"}`) when its head tree equals the default branch tree after repair, end `applied` with a reason naming the pull request number and `closed`, leave pull requests with a file difference open, and leave no open template pull request for a second confirmed run.

#### Scenario: Empty template pull request is closed and second run finds none
- **WHEN** a confirmed run of row 9 finds or repairs an open template pull request whose head tree equals the default branch tree
- **THEN** row 9 sends one `PATCH /repos/{repo}/pulls/{number}` with `{"state": "closed"}`, returns `applied` naming the pull request number and `closed`, and a second confirmed run finds no open template pull request

#### Scenario: Template pull request with a file difference stays open
- **WHEN** a confirmed run of row 9 finds an open template pull request whose head tree differs from the default branch tree
- **THEN** row 9 sends no close request and the pull request stays open

### Requirement: The onboard row edits no issue that quotes its marker
The `onboard` row SHALL take as its issue only an open issue whose body starts, after the leading whitespace, with `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`. It SHALL NOT edit, comment on or close an issue whose body holds the marker after other text.

#### Scenario: A clean round leaves a quoting issue alone
- **WHEN** the only open issue of the repository quotes the marker after other text, and the round finds no actionable row and no person step
- **THEN** the fake records no write, the result holds `issue_number` `None` and `issue_action` `none`, and the issue keeps its body and stays open

### Requirement: Row 9 does not add a file that a merged commit removed
Row 9 SHALL NOT add a template file that the default branch lacks when a commit in the history of the default branch removed it. Row 9 SHALL read that history with `GET /repos/<repo>/commits?sha=<default head>&path=<path>&per_page=1`, SHALL return the path as kept with the removing commit, and SHALL log the skip. A path that no commit ever held SHALL stay a file to add. An open template pull request that holds a removed path SHALL lose it with the next commit of the branch.

#### Scenario: A repository removed a template file
- **WHEN** a merged commit removed `.copier-answers.yml` from the default branch and `--confirm` runs
- **THEN** no tree write holds `.copier-answers.yml`, and the kept files name it with the removing commit

#### Scenario: A repository never held a template file
- **WHEN** no commit of the default branch ever held `.github/labels.yml` and `--confirm` runs
- **THEN** row 9 adds `.github/labels.yml`

### Requirement: The Service round sends no Qdrant request
The `onboard` row of the Service SHALL check rows 2 to 10, 12 and 16 (`ONBOARD_CHECK_ROWS`). It SHALL NOT check row 15 (RAG), because the Service holds no Qdrant key (#6518). The check pass, the write pass and the re-read of a round SHALL send no Qdrant request. `devops repos onboard` SHALL keep row 15 for a caller that holds the key.

#### Scenario: A round that needs the write pass
- **WHEN** the fake Qdrant client of the Qdrant seam is in place, and `run_onboard_for_repo` runs on a repository that needs the write pass
- **AND** the round runs the check pass, the write pass and the re-read
- **THEN** the round opens one draft template pull request, and the fake Qdrant client records no call

### Requirement: A failed render keeps the full output in the log

When the baseline render fails, the onboard run SHALL keep the full masked copier output on the error and SHALL log it once at WARNING from the logger `devops_cli.github.onboard.run`. The render SHALL write no log. The reason in the onboarding issue SHALL stay the cut error detail.

#### Scenario: One warning holds the full output

- **WHEN** a test in `tests/github/onboard/test_onboard_baseline.py` runs the onboard run with a failed render and captures the log records
- **THEN** exactly one WARNING record comes from `devops_cli.github.onboard.run`, it holds the full masked output, and `uv run pytest tests/github/onboard/test_onboard_baseline.py -q` passes

#### Scenario: A render failure with no output

- **WHEN** the render fails before it writes output, as when `copier` is not on PATH
- **THEN** the run logs no WARNING for that failure, and the onboarding issue still lists the `not readable` status and the agent step that installs `copier` (`BaselineUnreadableError` holds an `AgentStep` for this error, no person step)
