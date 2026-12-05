# repos-onboard Specification

## Purpose
How `devops repos onboard` reads, compares and writes the settings, the template files and the Service connection of one GitHub repository, from one baseline of the template repository, and which steps stay with a person (#6773, ADR 0035).

## Requirements

### Requirement: One row for each step
`devops repos onboard <owner>/<name>` SHALL print rows 0 to 16 in order: preflight, create, repository, security, Code Quality, environment, release secret, App check, labels, template pull request, ruleset, ready, webhook, Service, cluster, RAG and OpenSpec. Each row SHALL show its number, its name, its state and the changes, the reason or the person step of the state. `--only <row>,...` SHALL run only the named rows, and SHALL take each row number from 0 to the last row of the run.

#### Scenario: An onboarded repository
- **WHEN** a fake GitHub holds a repository that matches the baseline, including `openspec/config.yaml` and `openspec/specs/.gitkeep`, and `--plan` runs
- **THEN** each row from 0 to 16 is `present`, `skipped` or `not available`, and the command exits 0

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
- **WHEN** `--confirm` runs two times on a new repository of the fake GitHub, and its template pull request merges between the runs
- **THEN** the first run sends the writes of the routes, and the second run sends only GET requests and exits 0

### Requirement: Each write goes through the route table
Each write of the command SHALL go through one route of `ROUTES`, which names its row, method, path form and owner. No route SHALL write a setting of another owner: an organization settings route or transfer route of OpenTofu, a status label or a comment of the Service, or a direct write of a file to the default branch. A route of `POST /graphql` SHALL name its mutations, and the writer SHALL refuse a document with another top field.

#### Scenario: The table holds no route of another owner
- **WHEN** the route-ownership test reads `ROUTES`
- **THEN** no route matches an organization settings/team route (other than `/orgs/{org}/repos` for repository creation), transfer, issue label, issue comment, or contents route

#### Scenario: Each request of a run is a route
- **WHEN** `--confirm` runs on a new repository of the fake GitHub
- **THEN** each write request that the fake gets matches a route of `ROUTES`, and each GraphQL mutation is a mutation of a route

#### Scenario: A mutation outside its route
- **WHEN** a row sends `addComment` through the route `pull-ready`
- **THEN** the writer refuses it and sends no request

### Requirement: The baseline comes from the template at one ref
The command SHALL render the Copier template of `github.template_repository` with the `copier` program at the template ref: `--template-ref`, else `_commit` of `.copier-answers.yml` of the repository, else the latest release tag of the template repository. It SHALL validate the rendered `github/repository.yaml` with `templates/github-repository.schema.json` of the template at the same ref. A baseline that cannot be read SHALL make each row that reads it `not readable` with the reason.

#### Scenario: The latest release
- **WHEN** the repository has no `.copier-answers.yml` and no `--template-ref` is given
- **THEN** `copier copy` gets `--vcs-ref` with the `tag_name` of the latest release of the template repository

#### Scenario: A file that the schema refuses
- **WHEN** the rendered `github/repository.yaml` holds a key that the schema does not name
- **THEN** the baseline rows are `not readable`, and the reason names the schema

#### Scenario: No copier program
- **WHEN** `copier` is not on PATH
- **THEN** the baseline rows are `not readable`, the reason names the program, and a person step gives its install with the document of Copier

### Requirement: The answers file wins over the flags
When `.copier-answers.yml` is on the default branch, the command SHALL render with its answers and its `_commit`, and SHALL refuse with a usage error a flag that gives another value: `--scope`, `--release-flow`, `--release-type` or `--template-ref`.

#### Scenario: A scope that differs
- **WHEN** the answers file holds `scopes: api` and `--scope worker` is given
- **THEN** the command exits 2 with an error that names the flag and the file, and sends no write

### Requirement: The preflight stops a confirm
Row 0 SHALL read the OAuth scopes of a gh token and SHALL need `repo` and `workflow`. It SHALL probe the rulesets of the repository, and a 403 on a private repository SHALL mark the Free plan limit (D2). It SHALL fail when the baseline or a secret of the repository names `SERVICE_APP_*`. With `--confirm`, a failed row 0 SHALL stop the run before the first write. For a repository that does not exist, row 0 SHALL check the scopes before row 1 creates it.

#### Scenario: A token without workflow
- **WHEN** the token holds the scope `repo` only and `--confirm` runs
- **THEN** row 0 is `failed` and names `workflow`, and the fake GitHub gets no write

#### Scenario: A token without workflow and a create
- **WHEN** the fake GitHub has no repository, the token holds the scope `repo` only and `--create --visibility public --confirm` runs
- **THEN** row 0 is `failed`, row 1 is `skipped`, and the fake GitHub gets no write

### Requirement: The preflight of an App token reads no user
When the process acts as the GitHub App, row 0 SHALL send no `GET /user`, because GitHub refuses it to an installation token, and SHALL note that the token reports no OAuth scopes.

#### Scenario: The drift check as the App
- **WHEN** the process acts as the GitHub App, the fake GitHub refuses `GET /user` to an installation token, `service.repos` holds one onboarded repository, and `--all --plan` runs
- **THEN** the fake GitHub gets no `GET /user`, row 0 is `present` with the reason `the token reports no OAuth scopes`, and each request is a GET or the token exchange

### Requirement: The create row runs with create only
Row 1 SHALL be `present` when the repository exists. With `--create` and `--confirm` for a missing repository, Row 1 SHALL send `POST /user/repos` for the session login or `POST /orgs/{org}/repos` for another owner, with `auto_init`, `license_template: "mit"`, and `--visibility`. `PATCH /repos/{repo}` SHALL NOT carry `license_template`. Without `--create`, Row 1 SHALL be `failed` and later rows SHALL be `skipped`.

#### Scenario: A missing repository without create
- **WHEN** the fake GitHub has no repository and `--plan` runs
- **THEN** row 1 is `failed` and names `--create`, and rows 2 to 15 are `skipped`

#### Scenario: An organization owner uses the organization endpoint
- **WHEN** the session login is `dan-petty`, GitHub answers 404 for `GET /repos/retric-ai/devtools`, and `devops repos onboard retric-ai/devtools --create --visibility public --confirm` runs
- **THEN** the command sends one `POST /orgs/retric-ai/repos` request with `license_template: "mit"` and `private: false`, and no `POST /user/repos` request

#### Scenario: A new repository gets the MIT license
- **WHEN** the session login matches the owner, GitHub answers 404 for the repository, and `--create --visibility public --confirm` runs
- **THEN** the command sends one `POST /user/repos` request with `license_template: "mit"` and `private: false`

#### Scenario: The license stays out of an update request
- **WHEN** the repository already exists with drifted settings and `--confirm` runs
- **THEN** no `PATCH /repos/<owner>/<name>` request contains a `license_template` key

### Requirement: The settings rows follow the baseline
Row 2 SHALL compare the `repository` body of the baseline and `has_issues: true` with `GET /repos/<repo>` and SHALL send one `PATCH` with the keys that differ. Row 3 SHALL compare `vulnerability_alerts`, `private_vulnerability_reporting`, `immutable_releases`, `code_scanning_default_setup` and `actions_workflow_permissions` with their endpoints. A key of `security_and_analysis` that the live answer does not hold, and a default setup that answers 403 or 404, SHALL be `not available`.

#### Scenario: Merge commits are on
- **WHEN** the repository allows merge commits and `--confirm` runs
- **THEN** one `PATCH /repos/<repo>` holds `allow_merge_commit: false` and no key that matches

#### Scenario: A commit message that drifts
- **WHEN** only the squash commit message of the repository differs and `--confirm` runs
- **THEN** the `PATCH` holds the message and its title, because GitHub requires the title with the message

### Requirement: Code Quality that the plan does not have
Row 4 SHALL read `GET /repos/<repo>/code-quality/setup`. A 404 SHALL be `not available`, and the run SHALL go on. Another answer with a state other than `configured` SHALL get `PATCH` with `state: configured`.

#### Scenario: Not available
- **WHEN** the fake GitHub answers 404 for the Code Quality setup
- **THEN** row 4 is `not available`, and the next rows run

### Requirement: No release flow on a private Free repository
A private repository whose ruleset probe answers 403 SHALL get no release flow, also with `--release-flow`: the render SHALL answer `release_flow: false`, rows 5 and 6 SHALL be `skipped`, and no secret SHALL go to the repository. A 403 of the environments API SHALL be a person step with the document of environments.

#### Scenario: A private repository on the Free plan
- **WHEN** the repository is private, the rulesets probe answers 403 and `--confirm` runs
- **THEN** rows 5, 6 and 10 send no write, and the person steps name the plan limit

### Requirement: The release environment and its variable
Row 5 SHALL write each environment of the baseline with its deployment branch policy, each missing branch policy, and each variable from its setting: `RELEASE_APP_CLIENT_ID` from `github.release_app_client_id`. A variable with no value set SHALL be a person step that names the setting.

#### Scenario: A new environment
- **WHEN** the repository has no environment `release` and `--confirm` runs
- **THEN** the run sends `PUT` of the environment, `POST` of the policy `main` and `POST` of the variable with the configured value

### Requirement: The release key comes by reference
Row 6 SHALL check each secret of the environment by name, and SHALL seal and write a missing secret, or each secret with `--rotate-release-key`, through `sync_repository_secrets` with the environment. The value of `RELEASE_APP_PRIVATE_KEY` SHALL come from `--release-key-file` or from the credential `github.release_app_private_key`. No output, log record, plan or error text SHALL hold the value. A missing value SHALL be a person step that names the credential.

#### Scenario: A key from a file
- **WHEN** `--release-key-file` names a file that holds a known test value and `--confirm` runs
- **THEN** gh gets the sealed body on stdin, and neither the output nor the log records nor the argv of a program hold the value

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

### Requirement: The ruleset requires the reported and the declared checks
Row 10 SHALL write the ruleset `main` of the baseline with each required check of the live ruleset that no check run contradicts, each check run of the template pull request that ended `success` and is no matrix leg, and the required checks rule of the `github/repository.yaml` of the default branch. That file SHALL win for each parameter that it sets and each check that it names. It SHALL send `POST` when no ruleset has the name, and `PUT` only on a difference.

#### Scenario: The checks of the template pull request
- **WHEN** the check run `PR title / Semantic PR title` passed on the template pull request and `--confirm` runs
- **THEN** the ruleset requires that check and no other

#### Scenario: The checks of the repository file in a plan
- **WHEN** the `github/repository.yaml` of the default branch requires `K8s` and `Lint`, the live ruleset requires only `PR title / Semantic PR title`, and `--plan` runs
- **THEN** row 10 is `pending` with the change `ruleset main: required checks K8s, Lint, PR title / Semantic PR title`, and the run sends no write

#### Scenario: The checks of the repository file in a confirmed run
- **WHEN** that file requires `K8s` and `Lint` and sets the strict required status checks policy to true, the live ruleset requires `PR title / Semantic PR title`, and `--confirm` runs two times
- **THEN** the first run sends one `PUT` of the ruleset, which requires `K8s`, `Lint` and `PR title / Semantic PR title` with the strict policy, and the second run sends no write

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
`devops repos onboard --all --plan` SHALL run the plan of each repository of `service.repos`, SHALL print each report, and SHALL exit 1 when any of them has a `pending`, `failed` or `not readable` row.

#### Scenario: One repository drifts
- **WHEN** `service.repos` holds two repositories and one of them allows merge commits
- **THEN** both reports print, each request is a GET, and the command exits 1

### Requirement: The command is documented
`docs/repos/onboard.md` SHALL give the command, its modes, its rows and the person steps, and the README SHALL link it.

#### Scenario: The documents
- **WHEN** `uv run devops docs check` runs
- **THEN** it passes, and `docs/CLI_REFERENCE.md` lists `devops repos onboard` and not `devops roadmap onboard`

### Requirement: The drift check reports the state of each repository
`devops repos onboard --all --plan` SHALL set the gauge `devops_cli_repos_drift_rows` of each repository of `service.repos`, with the label `repo`, the key of the repository, and the label `state`. The series `drift` SHALL count the rows that are `pending`, `failed` or `waiting`, and the series `not_readable` the rows that are `not readable`. Each run SHALL set both series, zero included. A row that informs only SHALL NOT count.

#### Scenario: A pending change gives the drift report
- **WHEN** `service.repos` holds one onboarded repository that allows merge commits, and `--all --plan` runs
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

### Requirement: A key that the reply does not hold is not readable
Rows 2 and 10 SHALL compare only the top-level keys of the baseline that the reply of GitHub holds, and SHALL NOT give a key that the reply does not hold as a change. A row with such a key and no other difference SHALL be `not readable`: its reason SHALL name each such key, and a person step SHALL name the permission that GitHub needs and the command `devops repos onboard <repo> --plan --only <row>`.

#### Scenario: A reply without the merge settings
- **WHEN** the reply of `GET /repos/<repo>` holds none of the 8 merge keys of the baseline, each other key matches, and `--plan` runs
- **THEN** row 2 is `not readable` with no change, the reason names each merge key, a person step names Contents write and the document "Get a repository", and the run sends no write

#### Scenario: A reply without the merge settings and with another difference
- **WHEN** the reply of `GET /repos/<repo>` holds none of the 8 merge keys of the baseline and holds `has_issues: false`, and `--plan` runs
- **THEN** row 2 is `pending` with the one change `has_issues: True`, and the reason names each merge key

#### Scenario: A reply with the merge settings of the baseline
- **WHEN** the reply of `GET /repos/<repo>` holds each key of the baseline with its value, and `--plan` runs
- **THEN** row 2 is `present`

#### Scenario: A ruleset reply without the bypass actors
- **WHEN** the reply of `GET /repos/<repo>/rulesets/<id>` holds no `bypass_actors`, each other key matches the baseline, and `--plan` runs
- **THEN** row 10 is `not readable`, the reason names `bypass_actors`, a person step names write access to the ruleset, and the run sends no write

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

### Requirement: Row 10 refuses a repository file that does not load
A `github/repository.yaml` of the default branch that does not load, or that the schema of the template at the ref of the baseline refuses, SHALL make row 10 `not readable` with a reason that names the file, and row 10 SHALL send no write.

#### Scenario: A repository file that is not YAML
- **WHEN** the `github/repository.yaml` of the default branch is not valid YAML and `--confirm` runs
- **THEN** row 10 is `not readable`, the reason names the file and the line, and the run sends no write

### Requirement: A skipped check run adds no required check
Row 10 SHALL add a required check only from a check run of the template pull request that ended with the conclusion `success`. A check run that ended `skipped` SHALL add no check. Row 10 SHALL leave a live required check out of the desired ruleset when each check run of its name ended `skipped`, and the change line of the row SHALL name it after `; dropped`.

#### Scenario: Skipped reusable-workflow job
- **WHEN** the template pull request reported `K8s` as `skipped` and `PR title / Semantic PR title` as `success`
- **THEN** the ruleset `main` requires `PR title / Semantic PR title` and no check named `K8s`

#### Scenario: Passing check
- **WHEN** the template pull request reported `Tests` as `success`
- **THEN** the ruleset `main` requires `Tests`

#### Scenario: A live required check that only a skipped check run gave
- **WHEN** the live ruleset requires `K8s` and `PR title / Semantic PR title`, and the open template pull request reported `K8s` as `skipped`
- **THEN** row 10 is `pending` with the change `ruleset main: required checks PR title / Semantic PR title; dropped K8s`

### Requirement: A matrix leg gives way to its job name
Row 10 SHALL NOT add the name of a matrix leg as a required check when a check run of the name of its job ended with the conclusion `success`. A matrix leg is a check name of the shape `<job> (<values>)`. Row 10 SHALL leave out a live required check of that shape when a check run of the name of its job ended `success`, and the change line of the row SHALL name it after `; dropped`.

#### Scenario: Skipped matrix legs
- **WHEN** the template pull request reported `Tests & Coverage` as `success` and `Tests & Coverage (shard 1 of 5)` as `skipped`
- **THEN** the ruleset `main` requires `Tests & Coverage` and no check named `Tests & Coverage (shard 1 of 5)`

#### Scenario: Passing matrix legs
- **WHEN** the template pull request reported `Changed-Test Independence` and `Changed-Test Independence (run 1 of 3)` both as `success`
- **THEN** the ruleset `main` requires `Changed-Test Independence` and no check named `Changed-Test Independence (run 1 of 3)`

### Requirement: Row 9 reads the checks of the open template pull request
When the repository holds each rendered file and each agent file of the template, row 9 SHALL read the check runs of the head of the open template pull request, and SHALL record the names that ended `success` and the names that ended `skipped` for row 10. A merged or closed template pull request SHALL give row 10 no check name and no check to drop: row 10 then keeps each live required check and adds the checks of the baseline and of the `github/repository.yaml` of the default branch.

#### Scenario: An open template pull request of an onboarded repository
- **WHEN** the repository holds each file of the template, the live ruleset requires `K8s`, and its open template pull request reported `K8s` as `skipped` and `PR title / Semantic PR title` as `success`
- **THEN** row 9 is `present` and the change line of row 10 names `K8s` after `; dropped`

#### Scenario: A merged template pull request with a check name that no workflow reports now
- **WHEN** the repository holds each file of the template, the live ruleset requires only `PR title / Semantic PR title`, the head of its merged template pull request reported `Semantic PR title` as `success`, and `--confirm` runs
- **THEN** rows 9 and 10 are `present`, the run sends no write, and the ruleset does not require `Semantic PR title`

#### Scenario: A merged template pull request of an onboarded repository
- **WHEN** the repository holds each file of the template, the live ruleset requires `K8s`, its newest template pull request is merged with `K8s` as `skipped` and `PR title / Semantic PR title` as `success`, and `--confirm` runs
- **THEN** rows 9 and 10 are `present`, the run sends no write, and the ruleset still requires `K8s`

### Requirement: Row 10 keeps each live rule and stricter threshold
Row 10 of `devops repos onboard` SHALL keep each rule of the live ruleset. For a rule that the baseline also holds, it SHALL keep each live parameter whose value is stricter than the baseline value or that its comparison table does not rank, and it SHALL write the baseline value only where the live value is weaker.

#### Scenario: Live coverage rule kept
- **WHEN** the live `main` ruleset holds the `code_coverage` rule with `minimum_coverage` set to 90 and the baseline holds no `code_coverage` rule
- **THEN** the merged ruleset body holds the `code_coverage` rule with `minimum_coverage` set to 90.

#### Scenario: Higher coverage minimum kept
- **WHEN** the live `code_coverage` rule has `minimum_coverage` set to 90 and the baseline has `minimum_coverage` set to 80
- **THEN** the merged ruleset body holds `minimum_coverage` set to 90.

#### Scenario: Warnings kept over errors
- **WHEN** the live `code_quality` rule has `severity` set to `warnings` and the baseline has `errors`
- **THEN** the merged ruleset body holds `severity` set to `warnings`.

#### Scenario: Medium CodeQL threshold kept
- **WHEN** the live `code_scanning` rule holds a CodeQL tool with `security_alerts_threshold` set to `medium_or_higher` and the baseline holds `high_or_higher`
- **THEN** the merged ruleset body holds the CodeQL tool with `security_alerts_threshold` set to `medium_or_higher`.

#### Scenario: Review thread resolution kept
- **WHEN** the live `pull_request` rule has `required_review_thread_resolution` set to `true` and the baseline has `false`
- **THEN** the merged ruleset body holds `required_review_thread_resolution` set to `true`.

### Requirement: Row 10 keeps each live required check
Row 10 SHALL keep each required check entry of the live ruleset. It SHALL add each required check of the baseline, of the settings file of the default branch, and of the checks that reported on the template pull request.

#### Scenario: Live required checks rule kept
- **WHEN** the live `main` ruleset holds a `required_status_checks` rule with the check `Lint` and `strict_required_status_checks_policy` set to `true`, the baseline holds no `required_status_checks` rule, and the settings file of the default branch sets no parameter of that rule
- **THEN** the merged ruleset body holds the `required_status_checks` rule with the check `Lint` and `strict_required_status_checks_policy` set to `true`.

#### Scenario: A live check entry kept
- **WHEN** the live required checks rule requires the check `Lint` and the baseline required checks rule requires the check `Typecheck`
- **THEN** the merged ruleset body requires the checks `Lint` and `Typecheck`.

### Requirement: Row 10 ranks each live parameter of the required checks rule
Row 10 SHALL compare each live parameter of the required checks rule with the baseline value by the same rank table as the parameter of any other rule. It SHALL keep a live parameter that is stricter or that the table does not rank, and it SHALL write the baseline value where the live value is weaker. The required checks rule of the settings file of the default branch SHALL win for each parameter that it sets.

#### Scenario: A weaker live parameter takes the baseline value
- **WHEN** the live required checks rule sets `strict_required_status_checks_policy` to `false`, the baseline sets it to `true`, and the settings file of the default branch sets no parameter of that rule
- **THEN** the merged ruleset body sets `strict_required_status_checks_policy` to `true`.

#### Scenario: The repository file wins a live parameter
- **WHEN** the live required checks rule sets `strict_required_status_checks_policy` to `true` and the required checks rule of the settings file of the default branch sets it to `false`
- **THEN** the merged ruleset body sets `strict_required_status_checks_policy` to `false`, and the row sends one ruleset write.

### Requirement: Row 10 names each live setting that it keeps
Row 10 SHALL write one warning line that names the rule and the parameter of each live rule and each live parameter that it keeps because the baseline does not hold it or holds a weaker value. It SHALL write no warning line for a required check, because its change line names each required check; a kept live parameter of the required checks rule gets a warning line as any other kept parameter. It SHALL exit 0.

#### Scenario: Warning names the coverage rule
- **WHEN** the live `main` ruleset holds the `code_coverage` rule with `minimum_coverage` set to 90 and the baseline holds no `code_coverage` rule
- **THEN** the output holds one warning line that names `code_coverage` and `minimum_coverage`, the row is `present`, and the command exits 0.

#### Scenario: An unranked parameter stays
- **WHEN** the live `main` ruleset holds a rule parameter that the comparison table does not rank and the baseline does not hold it
- **THEN** the merged ruleset body holds the live parameter, and the output holds one warning line that names the rule and the parameter.

#### Scenario: Equal rulesets give no warning
- **WHEN** the live `main` ruleset equals the baseline ruleset
- **THEN** the output holds no warning line, the row is `present`, and the run sends no ruleset write.

#### Scenario: The required checks rule takes no warning
- **WHEN** the live `main` ruleset requires the check `PR title / Semantic PR title` and the baseline does not require it
- **THEN** the merged ruleset body requires that check, no warning line names the required checks rule, and the row is `present`.

### Requirement: Row 10 adds each baseline rule and check that the live ruleset lacks
Row 10 SHALL add each rule of the baseline ruleset, each parameter of a baseline rule, and each required check of the baseline that the live ruleset does not hold.

#### Scenario: Baseline required check added
- **WHEN** the baseline `main` ruleset requires the check `Lint` and the live ruleset does not require it
- **THEN** the merged ruleset body requires the check `Lint`.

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

### Requirement: Row 10 names each differing ruleset key and rule type
When a ruleset differs from the live ruleset, row 10 SHALL report each differing top-level key and each added, modified, or removed rule type in both `--plan` and `--confirm` outputs, and SHALL report `required checks` only when the required checks differ or checks are dropped.

#### Scenario: Baseline adds code_scanning and code_quality while checks match
- **WHEN** the live `main` ruleset matches `required_status_checks` but lacks `code_scanning` and `code_quality`
- **THEN** row 10 change lines in both `--plan` and `--confirm` name `code_scanning` and `code_quality` and do not include `required checks`

#### Scenario: Non-rule key and required checks both differ
- **WHEN** the live ruleset differs on `enforcement` as well as required checks
- **THEN** row 10 change lines include both the `enforcement` difference and the updated `required checks` list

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

### Requirement: Client ID read from the template repository
When `github.release_app_client_id` is not set, `devops repos onboard` SHALL read `RELEASE_APP_CLIENT_ID` from the `release` environment of `github.template_repository`, name that source on row 5, and emit the client ID person step only when that read finds no value.

#### Scenario: Setting absent and template repository holds the variable
- **WHEN** `github.release_app_client_id` is unset and the fake GitHub API returns `RELEASE_APP_CLIENT_ID` for `github.template_repository` on a matching repository
- **THEN** row 5 shows `present`, names the template repository as source, and adds no client ID person step

### Requirement: Once-only steps print one time per run
When running over more than one repository, `devops repos onboard` SHALL print each once-only person step once after the last report with the waiting repository count, and the private key step MUST state that one command serves each later repository.

#### Scenario: Two repositories wait for once-only steps
- **WHEN** `devops repos onboard --all --plan` runs over two repositories lacking both `RELEASE_APP_CLIENT_ID` and `RELEASE_APP_PRIVATE_KEY`
- **THEN** the output prints each once-only step once after the last report with count 2 and states one command serves each later repository

### Requirement: The webhook row checks the App webhook config
Row 12 SHALL read `GET /app/hook/config` with the Service App JWT when `service.webhook_url` differs from its default, and SHALL be `present` when the App webhook is configured for `service.webhook_url` with `content_type == "json"`. Otherwise row 12 SHALL be `person` (or `not_readable` if GitHub cannot be read), and it MUST NOT create or patch `/repos/<owner>/<name>/hooks` or write `service.webhook_secrets`.

#### Scenario: App webhook already configured
- **WHEN** `GET /app/hook/config` returns `service.webhook_url` and `content_type == "json"`
- **THEN** row 12 is `present`, no `/repos/<owner>/<name>/hooks` write is sent, and no `service.webhook_secrets` keyring entry is written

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
When the default branch needs no file of an open template pull request that row 9 repairs, row 11 SHALL be `skipped` with a reason and SHALL send no write or merge command, because a merge would only add an empty commit.

#### Scenario: A pull request that adds no file
- **WHEN** `--confirm` repairs a template pull request whose files the default branch holds, and its checks pass
- **THEN** row 11 is `skipped`, and no `gh pr merge` command is started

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
