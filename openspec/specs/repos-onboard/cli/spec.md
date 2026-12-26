# repos-onboard/cli Specification

## Purpose
How `devops repos onboard` onboards one GitHub repository that an OpenTofu root created: the settings that the provider cannot hold, the release key, the labels, the files of the template and the Service connection, and which steps stay with a person (#6773, ADR 0041).

## Requirements

### Requirement: One row for each step
`devops repos onboard <owner>/<name>` SHALL print rows 0, 3, 4 and 6 to 16 in order: preflight, security, Code Quality, release secret, App check, labels, template pull request, quality ruleset, ready, webhook, Service, cluster, RAG and OpenSpec. Each row SHALL show its number, its name, its state and the changes, the reason or the person step of the state. `--only <row>,...` SHALL run only the named rows of the command.

#### Scenario: An onboarded repository
- **WHEN** a fake GitHub holds a repository that matches the baseline, including `openspec/config.yaml` and `openspec/specs/.gitkeep`, and `--plan` runs
- **THEN** each row of the command is `present`, `skipped` or `not available`, the output holds no row 1, 2 or 5, and the command exits 0

#### Scenario: Only one row
- **WHEN** `--only 8` runs
- **THEN** the output holds row 8 and no other step row

#### Scenario: Only the OpenSpec row
- **WHEN** `--only 16` runs
- **THEN** the command is not refused and the output holds row 16 and no other step row

### Requirement: The modes send no more than they need
`--plan`, the default, SHALL send read requests only: GET requests to the API and the clone of the template by `copier`. `--dry-run` SHALL send no request, start no program and print the reads and writes of the route table. `--confirm` SHALL write. The command SHALL refuse two mode flags, and SHALL refuse `--all` with `--confirm`.

#### Scenario: A plan of a new repository
- **WHEN** `--plan` runs on a repository that differs from the baseline
- **THEN** each request to the fake GitHub is a GET, the rows that differ are `pending` with each change, and the command exits 1

#### Scenario: A dry run
- **WHEN** `--dry-run` runs
- **THEN** the fake GitHub gets no request, no program starts, and the output lists the write routes

#### Scenario: Two modes
- **WHEN** `--plan --confirm` runs
- **THEN** the command exits 2 with an error that names the mode flags and sends no request

### Requirement: A confirm writes only the differences
With `--confirm`, each row SHALL write only the values that differ from the baseline. A second `--confirm` on the repository that the first one onboarded SHALL send no write and SHALL exit 0. A run after a failed write SHALL go on from the live state.

#### Scenario: Two confirmed runs
- **WHEN** `--confirm` runs two times on a repository of the fake GitHub that holds no file of the template and no setting of the rows, and its template pull request merges between the runs
- **THEN** the first run sends the writes of the routes, and the second run sends only GET requests and exits 0

### Requirement: Each write goes through the route table
Each write of the command SHALL go through one route of `ROUTES`, which names its row, method, path form and owner. No route SHALL write a setting of another owner: a setting of a root of OpenTofu, an organization or transfer route of OpenTofu, a status label or a comment of the Service, or a direct write of a file to the default branch. A route of `POST /graphql` SHALL name its mutations, and the writer SHALL refuse a document with another top field.

#### Scenario: The table holds no route of another owner
- **WHEN** the route-ownership test reads `ROUTES`
- **THEN** no route matches a route of a root of OpenTofu, or an organization, transfer, issue label, issue comment or contents route

#### Scenario: Each request of a run is a route
- **WHEN** `--confirm` runs on a repository of the fake GitHub that holds no setting of the rows
- **THEN** each write request that the fake gets matches a route of `ROUTES`, and each GraphQL mutation is a mutation of a route

#### Scenario: A mutation outside its route
- **WHEN** a row sends `addComment` through the route `pull-ready`
- **THEN** the writer refuses it and sends no request

### Requirement: The answers file wins over the flags
When `.copier-answers.yml` is on the default branch, the command SHALL render with its answers and its `_commit`, and SHALL refuse with a usage error a flag that gives another value: `--scope`, `--release-flow`, `--release-type` or `--template-ref`.

#### Scenario: A scope that differs
- **WHEN** the answers file holds `scopes: api` and `--scope worker` is given
- **THEN** the command exits 2 with an error that names the flag and the file, and sends no write

### Requirement: The preflight of an App token reads no user
When the process acts as the GitHub App, row 0 SHALL send no `GET /user`, because GitHub refuses it to an installation token, and SHALL note that the token reports no OAuth scopes.

#### Scenario: The drift check as the App
- **WHEN** the process acts as the GitHub App, the fake GitHub refuses `GET /user` to an installation token, `service.repos` holds one onboarded repository, and `--all --plan` runs
- **THEN** the fake GitHub gets no `GET /user`, row 0 is `present` with the reason `the token reports no OAuth scopes`, and each request is a GET or the token exchange

### Requirement: Code Quality that the plan does not have
Row 4 SHALL read `GET /repos/<repo>/code-quality/setup`. A 404 SHALL be `not available`, and the run SHALL go on. Another answer with a state other than `configured` SHALL get `PATCH` with `state: configured`.

#### Scenario: Not available
- **WHEN** the fake GitHub answers 404 for the Code Quality setup
- **THEN** row 4 is `not available`, and the next rows run

### Requirement: No release flow on a private Free repository
A private repository whose ruleset probe answers 403 SHALL get no release flow, also with `--release-flow`: the render SHALL answer `release_flow: false`, row 6 SHALL be `skipped`, and no secret SHALL go to the repository.

#### Scenario: A private repository on the Free plan
- **WHEN** the repository is private, the rulesets probe answers 403 and `--confirm` runs
- **THEN** rows 6 and 10 send no write, and the person steps name the plan limit

### Requirement: The release key comes by reference
With `release_flow` true, row 6 SHALL check by name the secret `RELEASE_APP_PRIVATE_KEY` of the environment `release`. It SHALL seal a missing secret, or each time with `--rotate-release-key`, through `sync_repository_secrets`. The value SHALL come from `--release-key-file` or the credential `github.release_app_private_key`. No output, log record, plan or error SHALL hold it. A missing value SHALL be a person step that names the credential.

#### Scenario: A key from a file
- **WHEN** `--release-key-file` names a file that holds a known test value and `--confirm` runs
- **THEN** gh gets the sealed body on stdin, and neither the output nor the log records nor the argv of a program hold the value

#### Scenario: A release flow with no environment in the baseline
- **WHEN** `release_flow` is true, only `main` deploys to the environment `release`, which holds no secret, and `--confirm` runs
- **THEN** row 6 seals `RELEASE_APP_PRIVATE_KEY` into the environment `release`

### Requirement: The App check reads only
Row 7 SHALL read `GET /repos/<repo>/installation` with the JWT of each App whose ID and key the configuration holds, and SHALL send no write. A 404 SHALL be a person step that names the App. With no configured App, the row SHALL be `not readable` with the reason.

#### Scenario: An App that is not installed
- **WHEN** the fake GitHub answers 404 for the installation of the Service App
- **THEN** row 7 is `person`, the person steps name the App, and no request of the run is a PUT of an installation

### Requirement: Labels are created and never edited
Row 8 SHALL create each workflow label of the package and each label of `.github/labels.yml` that the repository lacks: the file of the default branch, else the rendered file. A label that differs SHALL be kept and listed.

#### Scenario: A differing label
- **WHEN** a label of the file has another color on GitHub and `--confirm` runs
- **THEN** the run creates the missing labels, lists the differing label as kept and sends no PATCH of a label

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
- **THEN** row 9 is `waiting`, and row 11 sends no write

#### Scenario: Matching open template pull request
- **WHEN** `--confirm --only 9,10,11` runs a second time on the template pull request that the first run opened, its files equal the files that the repository lacks, and its checks passed
- **THEN** the run sends no write, row 9 reports the passed checks, and row 11 marks the pull request ready and starts its merge

#### Scenario: One commit for a real file difference
- **WHEN** the open template pull request lacks one rendered file that the repository lacks, and `--confirm --only 9` runs
- **THEN** row 9 writes one commit with that file, and a second `--confirm --only 9` with the same files writes no commit

#### Scenario: Answer source changes from default to repository
- **WHEN** the answers of the render change their source from `default` to `repository` and render the same file bytes
- **THEN** the run sends no write and row 9 reports no template change

#### Scenario: Checks of the current head pass during the wait
- **WHEN** the check runs of the current head are pending, row 9 polls them, and they pass while a test advances the clock
- **THEN** row 9 is `applied`, and row 11 sends its writes

#### Scenario: A failed check on the current head
- **WHEN** a check run of the current head ended with conclusion `failure` and row 9 reads it
- **THEN** row 9 is `failed` and row 11 sends no write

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

### Requirement: The Service row runs only from a clean main
With `--confirm`, row 13 SHALL add the repository to `service.repos` and, unless `--no-deploy`, push `devops/devops-cli` with `--rotate` and deploy stack `devops` when it added the repository to `service.repos`. It SHALL do so only from a clean checkout of `origin/main` of devops-cli and, for a deploy, with an environment tree whose checkout is clean at its `origin/main` and which holds an Application and the Secret table. Else the row SHALL be `refused`.

#### Scenario: A dirty checkout
- **WHEN** `git status --porcelain` lists a file and `--confirm` runs
- **THEN** row 13 is `refused` and names the file count, the config file keeps its repository list, and no `devops k8s` program starts

#### Scenario: A clean main
- **WHEN** the checkout and the infra checkout are clean at `origin/main` and `--confirm` runs on a repository outside `service.repos`
- **THEN** the config file lists the repository, and the run starts push-secrets and deploy-stack, each with `--k8s-dir` at the tree that the row checked

#### Scenario: A dirty or stale infra checkout
- **WHEN** the infra checkout has a changed file, is not at `origin/main`, or its fetch fails
- **THEN** row 13 is `refused`, names the environment tree and the reason, and no `devops k8s` program starts

#### Scenario: A tree that cannot deploy
- **WHEN** no source gives a tree, the tree holds no Application or no `cluster-secrets.toml`, or it is in no git checkout
- **THEN** row 13 is `refused` with the reason, and no `devops k8s` program starts

### Requirement: The cluster row is a person step
With `--service`, row 14 SHALL add the person step of the services entry in the environment repository. Without `--service`, the row SHALL be `skipped`.

#### Scenario: A service repository
- **WHEN** `--service` is given
- **THEN** row 14 is `person`, and the person steps name the services entry

### Requirement: The RAG row reports the index
Row 15 SHALL print the `indexed`, `rag visibility` and `rag schedule` reads of the Qdrant points of the repository. With `--confirm` and a repository in `service.repos`, it SHALL run the ingestion pass for that repository alone and SHALL print the point count of each collection. The row SHALL not change the exit code.

#### Scenario: An unreadable store
- **WHEN** Qdrant cannot be read and every other row is `present`
- **THEN** the RAG reads are `not readable` with the reason, and the command exits 0

### Requirement: The person steps end the output
The output SHALL end with each person step that stays for the repository, each with the GitHub document that makes it a person step. A repository with no person step SHALL print that no step stays.

#### Scenario: A missing release key
- **WHEN** no release key is set and `--plan` runs on a public repository
- **THEN** the last lines name `devops config set github.release_app_private_key` and the document of Actions secrets

### Requirement: The drift check reads every Service repository
`devops repos onboard --all --plan` SHALL run the plan of each repository of `service.repos`, SHALL print each report, and SHALL exit 1 when any of them has a `pending`, `failed` or `not readable` row. With `--exit-zero`, such a row SHALL not change the exit code, and an error that stops the run SHALL still exit non-zero. The command SHALL refuse `--exit-zero` without `--all`.

#### Scenario: One repository drifts
- **WHEN** `service.repos` holds two repositories and one of them has immutable releases off
- **THEN** both reports print, each request is a GET, and the command exits 1

#### Scenario: A drift with --exit-zero
- **WHEN** `--all --plan --exit-zero` runs and a repository has immutable releases off
- **THEN** the drift gauge counts the row and the command exits 0

#### Scenario: --exit-zero without --all
- **WHEN** `--plan --exit-zero` runs on one repository
- **THEN** the command exits 2 and sends no request

### Requirement: The command is documented
`docs/repos/onboard.md` SHALL give the command, its modes, its rows and the person steps, and the README SHALL link it.

#### Scenario: The documents
- **WHEN** `uv run devops docs check` runs
- **THEN** it passes, and `docs/CLI_REFERENCE.md` lists `devops repos onboard` and not `devops roadmap onboard` *(example)*

### Requirement: The drift check reports the state of each repository
`devops repos onboard --all --plan` SHALL set the gauge `devops_cli_repos_drift_rows` of each repository of `service.repos`, with the label `repo`, the key of the repository, and the label `state`. The series `drift` SHALL count the rows that are `pending`, `failed` or `waiting`, and the series `not_readable` the rows that are `not readable`. Each run SHALL set both series, zero included. A row that informs only SHALL NOT count.

#### Scenario: A pending change gives the drift report
- **WHEN** `service.repos` holds one onboarded repository that has immutable releases off, and `--all --plan` runs
- **THEN** the series `drift` of the repository is above 0, the series `not_readable` is 0, the line of the repository says `drift`, and the command exits 1

#### Scenario: No change gives no drift report
- **WHEN** `service.repos` holds one onboarded repository, and `--all --plan` runs
- **THEN** both series of the repository are 0, the line of the repository says `clean`, and the command exits 0

#### Scenario: A row that is not readable gives its own state
- **WHEN** `service.repos` holds one onboarded repository, the program `copier` is not on PATH, and `--all --plan` runs
- **THEN** the series `drift` of the repository is 0, the series `not_readable` is above 0, the line of the repository says `not readable`, and the command exits 1

### Requirement: The drift check prints the state of each repository
After the reports, `devops repos onboard --all --plan` SHALL print one line for each repository with its state: `drift` when a row counts as drift, else `not readable` when a row counts as not readable, else `clean`. A run of one repository SHALL print no state line and SHALL set no gauge.

#### Scenario: One repository sets no gauge
- **WHEN** `devops repos onboard <owner>/<name> --plan` runs over an onboarded repository
- **THEN** the collector gets no point of `devops_cli_repos_drift_rows`

### Requirement: Template pull request requests the repository owner as reviewer
When row 9 of `devops repos onboard` holds a template pull request whose author differs from `ctx.options.repo.owner` and whose `requested_reviewers` does not include the owner, `--confirm` SHALL request a review from `ctx.options.repo.owner` through route `template-pull-reviewers` (`POST /repos/{repo}/pulls/{pull}/requested_reviewers`, `RouteOwner.TEMPLATE_PULL`). When the pull request author equals the repository owner, no `requested_reviewers` request SHALL be sent.

#### Scenario: Bot-authored template pull request requests owner review
- **WHEN** `devops repos onboard --confirm --only 9` creates the template pull request authored by `devops-cli-service[bot]` on `example-org/app`
- **THEN** `RouteWriter` sends `POST /repos/example-org/app/pulls/1/requested_reviewers` with `{"reviewers": ["example-org"]}`

#### Scenario: Owner-authored template pull request skips self-review
- **WHEN** `devops repos onboard --confirm --only 9` creates the template pull request authored by `example-org` on `example-org/app`
- **THEN** no request is sent to `POST /repos/example-org/app/pulls/1/requested_reviewers`

### Requirement: A default webhook URL is a person step
Row 12 SHALL report the state `person` with one step that names the setting `service.webhook_url` when the setting holds its default value. It SHALL send no request to a repository hooks route and SHALL plan no hook in that case.

#### Scenario: A default webhook URL plans no hook
- **WHEN** a test in `tests/commands/test_repos_onboard.py` runs `devops repos onboard example-org/app --plan` over the fake GitHub API with `service.webhook_url` at its default value
- **THEN** row 12 holds the state `person`, its step names `service.webhook_url`, the row holds no change, and the fake records no request to a hooks route

#### Scenario: A confirm with the default webhook URL writes no hook
- **WHEN** a test in `tests/commands/test_repos_onboard.py` runs `devops repos onboard example-org/app --confirm --only 12` over the fake GitHub API with `service.webhook_url` at its default value
- **THEN** the fake records no POST and no PATCH to a hooks route, and row 12 holds the state `person`

### Requirement: The OpenSpec row reads present
`devops repos onboard` SHALL print row 16 `openspec` as `present` when the default branch holds `openspec/config.yaml` with `schema: spec-driven` and the folder `openspec/specs/` exists, and the command SHALL write nothing for that row.

#### Scenario: A complete OpenSpec setup
- **WHEN** The default branch holds `openspec/config.yaml` with the schema `spec-driven` and `openspec/specs/.gitkeep`, and `--plan` runs
- **THEN** Row 16 is `present`, the row writes nothing, and the command exits 0

### Requirement: The OpenSpec row reads missing
The command SHALL print row 16 as `missing`, with `openspec/config.yaml` in its reason, when the default branch holds no `openspec/config.yaml` and the head of the open template pull request that row 9 recorded in the same run does not pass the present conditions. When that pull request is open, the reason SHALL also name the condition that its head fails.

#### Scenario: A repository with no OpenSpec
- **WHEN** The default branch holds no `openspec/config.yaml` and no template pull request is open
- **THEN** Row 16 is `missing`, its reason names `openspec/config.yaml`, and the command exits 1

#### Scenario: A template pull request with no specs folder
- **WHEN** The default branch holds no `openspec/config.yaml`, and the open template pull request holds it and no `openspec/specs/`
- **THEN** Row 16 is `missing`, and its reason names `openspec/config.yaml` and the specs folder that the pull request lacks

### Requirement: The OpenSpec row reads invalid
The command SHALL print row 16 as `invalid`, with the failed condition in its reason, when the default branch holds `openspec/config.yaml`, no open template pull request passes the present conditions, and the file does not parse as YAML, names a schema other than `spec-driven`, or the folder `openspec/specs/` does not exist. For a missing specs folder the reason SHALL name the next step: the `copier update` of the template or a commit of `openspec/specs/.gitkeep`.

#### Scenario: A config file of another schema
- **WHEN** `openspec/config.yaml` names a schema other than `spec-driven`
- **THEN** Row 16 is `invalid` and its reason names the schema that it read

#### Scenario: A config file that does not parse
- **WHEN** `openspec/config.yaml` is not valid YAML
- **THEN** Row 16 is `invalid` and its reason names the parse failure

#### Scenario: No specs folder
- **WHEN** `openspec/config.yaml` names `spec-driven` and the default branch holds no file under `openspec/specs/`
- **THEN** Row 16 is `invalid`, and its reason names `openspec/specs/` and the `copier update` step

### Requirement: The OpenSpec row reads waiting on the template pull request
The command SHALL print row 16 as `waiting`, with the number of the open template pull request in its reason, when the default branch fails the present conditions and the head of the template pull request that row 9 recorded in the same run passes them. With `--only 16`, row 9 does not run, and the row SHALL read the default branch alone.

#### Scenario: A config file only on the template branch
- **WHEN** The default branch holds no `openspec/config.yaml` and the open template pull request holds it and `openspec/specs/.gitkeep`
- **THEN** Row 16 is `waiting`, its reason names that pull request, and the row does not make the command exit 1

#### Scenario: A specs folder only on the template branch
- **WHEN** The default branch holds `openspec/config.yaml` and no `openspec/specs/`, and the open template pull request adds `openspec/specs/.gitkeep`
- **THEN** Row 16 is `waiting` and not `invalid`

### Requirement: The OpenSpec states count as drift
The drift check SHALL count `missing` and `invalid` of row 16 as drift, because both make the command exit 1.

#### Scenario: A repository with an invalid OpenSpec setup
- **WHEN** The drift check reads a repository whose row 16 is `invalid`
- **THEN** The repository is reported as drift and not as clean

### Requirement: The OpenSpec config comes from the repository template
The command SHALL write `openspec/config.yaml` and `openspec/specs/.gitkeep` only as files of the render of the repository template, and devops-cli SHALL hold no OpenSpec config template of its own.

#### Scenario: The written config file
- **WHEN** `--confirm` adds `openspec/config.yaml` to a repository
- **THEN** The file in the template pull request equals the file of the render of the template, byte for byte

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

### Requirement: The merged tree passes the strict OpenSpec validation
After the template pull request merges, the pinned `openspec validate --specs --strict` SHALL exit 0 over the OpenSpec tree of the default branch, and a live test SHALL run that pinned command over the merged tree of a scratch repository that the git fake builds.

#### Scenario: A scratch repository
- **WHEN** The test merges the template pull request in a scratch repository that the git fake builds and runs the pinned `openspec validate --specs --strict` over the merged files
- **THEN** The run exits 0 and the default branch holds the OpenSpec config file and the specs placeholder

### Requirement: The onboard document describes the OpenSpec row
`docs/repos/onboard.md` SHALL describe the `openspec` row, its states and the OpenSpec files of the repository template, and `uv run devops docs check` SHALL exit 0 on the document.

#### Scenario: The onboard document
- **WHEN** A reader opens `docs/repos/onboard.md` after the merge
- **THEN** The document names `present`, `missing`, `invalid` and `waiting`, the marked `Product:` context line and `openspec/specs/.gitkeep`, and `uv run devops docs check` exits 0

### Requirement: Derive missing template answers from an existing repository
When `.copier-answers.yml` is absent, `derive_answers` SHALL derive `release_type` from `release-please-config.json` and `scopes` from sorted `scope/*` labels, raising `BaselineUnreadableError` naming `--release-type` on invalid JSON; explicit `--release-type` and `--scope` flags MUST override derived values.

#### Scenario: Existing python repository without answers file
- **WHEN** `.copier-answers.yml` is absent, `release-please-config.json` sets `"release-type": "python"`, and labels include `scope/roadmap` and `scope/cli`
- **THEN** `derive_answers` returns `{"release_type": "python", "scopes": "cli,roadmap"}` and `render_answers` passes those values to Copier when flags are omitted

#### Scenario: Flag overrides derived answer
- **WHEN** `render_answers` receives `derived={"release_type": "python", "scopes": "cli,roadmap"}` and options with `--release-type node`
- **THEN** the returned answers hold `release_type="node"` and keep `scopes="cli,roadmap"`

#### Scenario: New empty repository keeps template defaults
- **WHEN** `derive_answers` receives no config text and no `scope/*` labels
- **THEN** it returns `{}` so Copier keeps its defaults

#### Scenario: Invalid release-please config stops the render
- **WHEN** `derive_answers` receives `{` as `release-please-config.json`
- **THEN** it raises `BaselineUnreadableError` whose message names `--release-type`

### Requirement: Remove a file of an old baseline
Row 9 SHALL remove from `ci/repository-template` each file absent from both the default branch and the new baseline, and keep or restore default-branch text for files outside the new baseline.

#### Scenario: Open template pull request with a dropped file
- **WHEN** `ci/repository-template` holds `version.txt`, the default branch holds every new baseline file, and `version.txt` is not in the new baseline
- **THEN** confirming row 9 removes `version.txt` from the branch tree and records `remove version.txt`, while planning lists `remove version.txt` without writing

### Requirement: Keep a file of the default branch
Row 9 SHALL preserve each path held by the default branch outside the new baseline with the default branch's text on `ci/repository-template`.

#### Scenario: Default branch file differs on the template branch
- **WHEN** `ci/repository-template` holds `README.md` with stale text while the default branch holds `README.md` with current text outside the baseline
- **THEN** confirming row 9 restores `README.md` to the default branch text and records no `remove README.md`

### Requirement: Once-only steps print one time per run
When running over more than one repository, `devops repos onboard` SHALL print each once-only person step once after the last report with the waiting repository count, and the private key step MUST state that one command serves each later repository.

#### Scenario: Two repositories wait for once-only steps
- **WHEN** `devops repos onboard --all --plan` runs over two repositories whose environment `release` holds no `RELEASE_APP_PRIVATE_KEY`, and no release key is set
- **THEN** the output prints the step of the private key once after the last report with count 2 and states one command serves each later repository

### Requirement: The webhook row checks the App webhook config
Row 12 SHALL read `GET /app/hook/config` and `GET /app` with the Service App JWT through `app_get_page` when `service.webhook_url` differs from its default. It SHALL report `present` when URL, `content_type == "json"`, secret, and every event of `CONST_ROADMAP_WEBHOOK_EVENTS` match; otherwise `person` (naming missing events and `Permissions & events` with no secret value) or `not_readable`, without sending writes.

#### Scenario: App webhook already configured
- **WHEN** `GET /app/hook/config` returns `service.webhook_url` and `content_type == "json"`, and `GET /app` returns every event of `CONST_ROADMAP_WEBHOOK_EVENTS`
- **THEN** row 12 is `present` with no missing-event step, no `/repos/<owner>/<name>/hooks` write is sent, and no `service.webhook_secrets` keyring entry is written

#### Scenario: App omits a required webhook event
- **WHEN** `GET /app` omits `issues` from `events` and row 12 runs
- **THEN** row 12 is `person` with one step naming `issues` and `Permissions & events`, holds no webhook secret value, records one `GET /app` request, and sends no write request

#### Scenario: Default webhook URL
- **WHEN** `service.webhook_url` still holds its default value
- **THEN** row 12 is `person` naming `service.webhook_url` and sends no hook request

### Requirement: Scopes from the labels file
When `.copier-answers.yml` is absent and `--scope` is omitted, `onboard` SHALL derive `scopes` from `scope/*` entries in the repository's `.github/labels.yml` (falling back to repository labels when `.github/labels.yml` is absent), excluding template-managed scopes `ci`, `deps`, and `docs`.

#### Scenario: A labels file holding template scopes and repository scopes
- **WHEN** `.github/labels.yml` contains `scope/ci`, `scope/deps`, `scope/docs`, `scope/infra`, and `scope/k8s` and `--scope` is omitted
- **THEN** the derived `scopes` answer is `infra,k8s` without `ci`, `deps`, or `docs`

### Requirement: Plan names the source of each answer
The onboard plan report SHALL print each template answer with its value and source (`option`, `repository`, or `default`).

#### Scenario: Plan report prints repository and option answer sources
- **WHEN** `onboard` runs on a repository with `.github/labels.yml` holding `scope/infra` and no `--scope` flag
- **THEN** the rendered report includes `scopes` with value `infra` and source `repository`

### Requirement: Agent step for the services entry
The onboard report SHALL list the services entry of the environment repository as an agent step with its command, its limit and its review, and MUST NOT list it as a person step.

#### Scenario: A new service repository
- **WHEN** A test builds the report of devops repos onboard --service from a fixed new-repository input.
- **THEN** The report lists the services entry under agent steps, and no person step names the services entry.

### Requirement: Agent step for the deploy steps
The onboard report SHALL list each deploy step of the environment tree as an agent step with its command, its limit and its review, and MUST NOT list a deploy step as a person step.

#### Scenario: The deploy steps of a new service repository
- **WHEN** A test builds the report of devops repos onboard --service from a fixed new-repository input.
- **THEN** The report lists each deploy step under agent steps, and no person step names a deploy step.

### Requirement: Agent step for the overrides file
The onboard report SHALL list the devops-cli-config-overrides file of row 13 as an agent step with its command, its limit and its review, and MUST NOT list it as a person step.

#### Scenario: The overrides file of row 13
- **WHEN** A test builds the report of devops repos onboard --service from a fixed new-repository input.
- **THEN** The report lists the overrides file under agent steps, and no person step names the overrides file.

### Requirement: Agent step for the copier install
The onboard report SHALL list the install of copier as an agent step that names the devtools image, and MUST NOT list it as a person step.

#### Scenario: The copier install of a new repository
- **WHEN** A test builds the report of devops repos onboard --service from a fixed new-repository input.
- **THEN** The report lists the install of copier under agent steps with the devtools image, and no person step names the install of copier.

### Requirement: Person steps that stay with a person
The onboard report SHALL keep the App install, a token scope, the App webhook URL, a paid plan for rulesets and the merge of the template pull request under person steps.

#### Scenario: The steps that GitHub keeps for a person
- **WHEN** A test builds the report of devops repos onboard --service from a fixed new-repository input.
- **THEN** Each of the five steps stays under person steps.

### Requirement: Each agent step names its limit and its review
Each agent step SHALL name its action, the command when the step runs one, its limit and the review by a second agent, and MUST NOT name a merge of a pull request.

#### Scenario: The words of each agent step
- **WHEN** A test reads each agent step of the report of devops repos onboard --service.
- **THEN** Each step names an action, its command when it has one, a limit and a review by a second agent, and no step names a merge of a pull request.

### Requirement: Agent steps section before person steps
The onboard report SHALL put the agent steps in an Agent steps section before the Person steps section.

#### Scenario: The order of the report sections
- **WHEN** A test builds the report of devops repos onboard --service from a fixed new-repository input.
- **THEN** The Agent steps section comes before the Person steps section.

### Requirement: A failed render names the failing line and the command

When the `copier` render fails, the baseline reason SHALL hold each output line that starts with `error:` or `fatal:`, then the `Command line:` line, with the plumbum indent removed. When no such line exists, it SHALL hold the last line. It SHALL cut the result to `CONST_MAX_ERROR_DETAIL_LENGTH` and mask secrets.

#### Scenario: A git fetch failure with a ref line

- **WHEN** a test in `tests/github/onboard/test_onboard_baseline.py` gives the render a failed run in the plumbum form: a `Command line: | git remote update --prune` line, a `Stderr: | error: ...` line, and a last `| * [new ref] ...` line; the `error:` line and the git command line together are not longer than `CONST_MAX_ERROR_DETAIL_LENGTH`
- **THEN** the baseline error message holds the full `error:` line and the full git command, holds no plumbum indent and no ref line; `uv run pytest tests/github/onboard/test_onboard_baseline.py -q` passes

#### Scenario: A long failure is cut at the bound

- **WHEN** a test in the same file gives the render a failed run in the same form, with an `error:` line shorter than `CONST_MAX_ERROR_DETAIL_LENGTH` and a git command line that makes the joined text longer than `CONST_MAX_ERROR_DETAIL_LENGTH`
- **THEN** the detail after the `(exit N):` prefix of the message is exactly `CONST_MAX_ERROR_DETAIL_LENGTH` characters long, holds the `error:` line, and lacks the end of the command line (the constant bounds the detail only, the fixed prefix of the message is not part of the bound); `uv run pytest tests/github/onboard/test_onboard_baseline.py -q` passes

#### Scenario: A failure with no error line

- **WHEN** a test in the same file gives the render a failed run whose output holds no `error:`, `fatal:` or `Command line:` line
- **THEN** the baseline error message holds the last line, and `uv run pytest tests/github/onboard/test_onboard_baseline.py -q` passes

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
- **THEN** row 9 reports no change, writes no commit, keeps the head of the pull request, and row 11 starts its merge

#### Scenario: SHA-256 file of the default branch equals the render
- **WHEN** the repository has the `sha256` object format and its default branch holds a template file whose tree entry is the 64-character SHA-256 blob ID of the render, and `--confirm` runs
- **THEN** row 9 counts the file as held, names no kept file, and writes no file for it

### Requirement: A leaf repository takes no template file
`github.leaf_repositories` SHALL hold `owner/name` entries, and SHALL be empty by default. For a repository that the list names, under the name of the run or the name that GitHub gives, rows 9 and 11 SHALL be `skipped` with a reason that names the setting. They SHALL send no write. The command SHALL refuse an entry that is not `owner/name`.

#### Scenario: A confirm over a leaf repository
- **WHEN** the list names a repository that lacks each template file, also in another case, and `--confirm --only 9,11` runs
- **THEN** rows 9 and 11 are `skipped`, their reason names `github.leaf_repositories`, and the run sends no write and starts no merge

#### Scenario: A repository that the list does not name
- **WHEN** the list names another repository and `--plan --only 9` runs
- **THEN** row 9 is `pending`

#### Scenario: A round of the Service
- **WHEN** the list names a repository of `service.repos` and the round of the Service runs
- **THEN** the round creates the missing labels, writes no branch and opens no pull request, and its onboarding issue does not name the template pull request

#### Scenario: An entry with no owner
- **WHEN** the setting holds `devtools`
- **THEN** the settings refuse it and name `github.leaf_repositories`

### Requirement: Drift of a plan is a verdict
The command `devops repos onboard` in plan mode SHALL exit 1 through `VerdictExit` when a row is pending, waiting, missing or invalid, so the command metrics record the status `verdict`. It SHALL exit 1 as a command error when a row is failed or not readable, and when a `--confirm` run has a finding.

#### Scenario: Pending row in a plan
- **WHEN** The test `test_a_plan_with_a_pending_row_records_the_status_verdict` in `tests/commands/test_repos_onboard.py` runs a plan on a repository with immutable releases off
- **THEN** the exit code is 1 and the status is `verdict`

#### Scenario: Row that is not readable
- **WHEN** The test `test_a_plan_with_a_row_that_is_not_readable_records_the_status_error` in `tests/commands/test_repos_onboard.py` runs a plan with no `copier`
- **THEN** the exit code is 1 and the status is `error`

### Requirement: Template renders of one process run one at a time
`devops repos onboard` and the Service `onboard` job SHALL NOT run two Copier renders of one process at the same time, so that no two renders refresh the shared mirror together.

#### Scenario: Two lanes render at once
- **WHEN** two threads of one process start a render
- **THEN** the second Copier run starts after the first one ends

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

### Requirement: Row 10 creates the quality ruleset only
Row 10 SHALL send `POST /repos/<repo>/rulesets` with the ruleset `quality` and the one rule `code_quality` of severity `errors` only when the repository has no ruleset `quality`, its `main` holds no moved rule, and GitHub gives it Code Quality. It SHALL keep an existing `quality`, and SHALL send no write to `main`. Its code SHALL name `integrations/terraform-provider-github#3664`.

#### Scenario: A repository with no quality ruleset
- **WHEN** the repository has no ruleset `quality` and `--confirm` runs two times
- **THEN** the first run sends one `POST /repos/<repo>/rulesets` with the name `quality` and the one rule `code_quality`, row 10 lists the change, and the second run sends no write

#### Scenario: A quality ruleset with other thresholds
- **WHEN** the repository has a ruleset `quality` with `code_quality` of severity `warnings` and a rule `code_coverage`, and `--confirm` runs
- **THEN** row 10 is `present`, and the run sends no write to a ruleset

#### Scenario: The live main still holds a moved rule
- **WHEN** the repository has no ruleset `quality`, its live ruleset `main` holds `code_quality`, and `--confirm` runs
- **THEN** the run sends no write to a ruleset, and row 10 is `person` with an agent step that names `devops tf converge`

#### Scenario: A plan of the account with no Code Quality
- **WHEN** the repository has no ruleset `quality`, GitHub answers 404 for the Code Quality setup, and `--confirm` runs
- **THEN** row 10 is `not available`, and the run sends no write to a ruleset

#### Scenario: The rulesets cannot be read
- **WHEN** GitHub refuses the list of the rulesets of a public repository and `--confirm` runs
- **THEN** row 10 sends no write to a ruleset

### Requirement: A row number of OpenTofu is refused
`--only` SHALL refuse the numbers 1, 2 and 5 with a usage error that names the root `tf/github/<owner>` of dan-petty/homelab, because the roots of OpenTofu hold their settings (ADR 0041, ADR 0063). The options `--create` and `--visibility` SHALL NOT exist.

#### Scenario: A row that OpenTofu holds
- **WHEN** `--only 2` runs
- **THEN** the command exits 2 with an error that names `tf/github/<owner>`, and the fake GitHub gets no request

#### Scenario: The create option
- **WHEN** `--create --visibility public` is given
- **THEN** the command exits 2 with the error of an unknown option, and the fake GitHub gets no request

### Requirement: The routes of OpenTofu are not routes of the command
`ROUTES` SHALL hold no route of a setting that a root of OpenTofu holds: a create or a `PATCH` of a repository, a write of an environment or of its branch policies, `vulnerability-alerts`, `actions/permissions/workflow`, and `PUT` or `DELETE` of a ruleset. Under `/environments/`, the command SHALL write only the release secret and the variable `RELEASE_APP_KEY_FINGERPRINT`, which no root holds.

#### Scenario: The route-ownership test
- **WHEN** the route-ownership test reads `ROUTES`
- **THEN** no route matches one of these routes

#### Scenario: A run on a repository that a root created
- **WHEN** `--confirm` runs on a repository of the fake GitHub that holds the settings of its root and no setting of the rows
- **THEN** no request reads or writes `vulnerability-alerts` or `actions/permissions/workflow`, the ruleset `main` keeps its text, and the one REST write under `/environments/` is `RELEASE_APP_KEY_FINGERPRINT`

### Requirement: The baseline is the rendered template at one ref
The command SHALL render the Copier template of `github.template_repository` with the `copier` program at the template ref: `--template-ref`, else `_commit` of `.copier-answers.yml` of the repository, else the latest release tag of the template repository. The baseline SHALL be the rendered files, and the command SHALL read no `github/repository.yaml` and no schema of the template. A baseline that cannot be read SHALL make each row that reads it `not readable` with the reason.

#### Scenario: The latest release
- **WHEN** the repository has no `.copier-answers.yml` and no `--template-ref` is given
- **THEN** `copier copy` gets `--vcs-ref` with the `tag_name` of the latest release of the template repository

#### Scenario: No copier program
- **WHEN** `copier` is not on PATH
- **THEN** the baseline rows are `not readable`, the reason names the program, and an agent step gives its install

#### Scenario: No settings file
- **WHEN** the rendered template holds no `github/repository.yaml`, and `--plan` runs
- **THEN** no row is `not readable` for that file, and the run reads no schema of the template

### Requirement: The preflight stops a confirm before the first write
Row 0 SHALL read the OAuth scopes of a gh token and SHALL need `repo` and `workflow`. It SHALL probe the rulesets of the repository, and a 403 on a private repository SHALL mark the Free plan limit. It SHALL fail when a secret of the repository names `SERVICE_APP_*`. With `--confirm`, a failed row 0 SHALL stop the run before the first write.

#### Scenario: A token without workflow
- **WHEN** the token holds the scope `repo` only and `--confirm` runs
- **THEN** row 0 is `failed` and names `workflow`, and the fake GitHub gets no write

### Requirement: A missing repository goes to OpenTofu
For a repository that does not exist, row 0 SHALL fail with an agent step that names the roots `tf/github/<owner>` and `tf/github/<owner>-private` of dan-petty/homelab, its command `devops tf converge <root>`, its limit and its review. Each later row SHALL be `skipped`.

#### Scenario: A missing repository
- **WHEN** the fake GitHub has no repository of the name and `--confirm` runs
- **THEN** row 0 is `failed`, its agent step names `tf/github/<owner>`, each later row is `skipped`, and the fake GitHub gets no write

### Requirement: The security row writes only what the provider cannot hold
Row 3 SHALL turn on private vulnerability reporting and immutable releases, and SHALL configure the code scanning default setup with the query suite `default`. It SHALL write only a value that differs from its live value, and SHALL send no request to `vulnerability-alerts` or `actions/permissions/workflow`. A setting that answers 403 or 404 SHALL be `not available`, except the 403 of a rate limit, which SHALL make the row `not readable`. The code of each call SHALL name its upstream item.

#### Scenario: Immutable releases are off
- **WHEN** the repository has immutable releases off and `--confirm` runs
- **THEN** the run sends one `PUT /repos/<repo>/immutable-releases`, and no request to `vulnerability-alerts` or `actions/permissions/workflow`

#### Scenario: A default setup that GitHub refuses
- **WHEN** the fake GitHub answers 403 for the code scanning default setup and `--plan` runs
- **THEN** row 3 names the default setup as not available, and the next rows run

#### Scenario: A rate limit
- **WHEN** the fake GitHub answers a read of row 3 with the 403 of a rate limit
- **THEN** row 3 is `not readable`, and it names no setting as not available

### Requirement: An unready release environment is an agent step
With the release flow, row 6 SHALL seal the release key only into an environment whose custom branch policies are exactly `main` of type `branch`. Else, and with no such environment, row 6 SHALL be `person`, SHALL write nothing, SHALL name the fault and SHALL give the agent step that applies the OpenTofu root, with its command, limit and review.

#### Scenario: A repository with no release environment
- **WHEN** GitHub has no environment `release` and `--confirm --only 6` runs
- **THEN** row 6 is `person`, its agent step names `devops tf converge`, and the run seals no secret

#### Scenario: An environment that another branch can deploy to
- **WHEN** `release` has no deployment branch policy or one that is not exactly `main`, and `--confirm --only 6 --rotate-release-key` runs
- **THEN** row 6 is `person`, its reason says that the environment does not limit deployment to `main`, and the run seals no secret
