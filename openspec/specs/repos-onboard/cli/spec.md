# repos-onboard/cli Specification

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
The command SHALL render the Copier template of `github.template_repository` with the `copier` program at the template ref: `--template-ref`, else `_commit` of `.copier-answers.yml`, else the latest release tag of that repository. If that ref holds `templates/github-repository.schema.json`, it SHALL validate `github/repository.yaml` with it, else SHALL check the shape of the keys that row 10 reads. A baseline that cannot be read SHALL make each row that reads it `not readable` with the reason.

#### Scenario: The latest release
- **WHEN** the repository has no `.copier-answers.yml` and no `--template-ref` is given
- **THEN** `copier copy` gets `--vcs-ref` with the `tag_name` of the latest release of the template repository

#### Scenario: A file that the schema refuses
- **WHEN** the template holds the schema and the rendered `github/repository.yaml` holds a key that the schema does not name
- **THEN** the baseline rows are `not readable`, and the reason names the schema

#### Scenario: A template ref with no schema
- **WHEN** the template holds no `templates/github-repository.schema.json` at the ref
- **THEN** the baseline rows are not `not readable` for that reason

#### Scenario: A settings file of a wrong shape
- **WHEN** the template holds no schema and the `github/repository.yaml` of the repository holds `rulesets: 5`
- **THEN** row 10 is `not readable`, and the reason names the file and holds no content of it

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
Row 2 SHALL compare `has_issues: true` and the `repository` body of the baseline, if any, with `GET /repos/<repo>` and SHALL send one `PATCH` with the keys that differ. Row 3 SHALL compare each of `vulnerability_alerts`, `private_vulnerability_reporting`, `immutable_releases`, `code_scanning_default_setup` and `actions_workflow_permissions` that the baseline holds. A `security_and_analysis` key that the live answer lacks, and a default setup that answers 403 or 404, SHALL be `not available`.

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
A private repository whose ruleset probe answers 403 SHALL get no release flow, also with `--release-flow`: the render SHALL answer `release_flow: false`, rows 5 and 6 SHALL be `skipped`, and no secret SHALL go to the repository. A 403 of the environments API in row 5 SHALL be a person step with the document of environments.

#### Scenario: A private repository on the Free plan
- **WHEN** the repository is private, the rulesets probe answers 403 and `--confirm` runs
- **THEN** rows 5, 6 and 10 send no write, and the person steps name the plan limit

### Requirement: The release environment and its variable
Row 5 SHALL write each environment of the baseline with its deployment branch policy, each missing branch policy, and each variable from its setting: `RELEASE_APP_CLIENT_ID` from `github.release_app_client_id`. A variable with no value set SHALL be a person step that names the setting. With no environment in the baseline, row 5 SHALL be `skipped`, and if `release_flow` is true its reason SHALL name the OpenTofu module of dan-petty/infra.

#### Scenario: A new environment
- **WHEN** the repository has no environment `release` and `--confirm` runs
- **THEN** the run sends `PUT` of the environment, `POST` of the policy `main` and `POST` of the variable with the configured value

#### Scenario: A baseline with no environment
- **WHEN** the rendered file holds no `environments` and `release_flow` is true
- **THEN** row 5 is `skipped`, and the reason names the OpenTofu module

### Requirement: The release key comes by reference
Row 6 SHALL check by name each secret of each baseline environment, or, with none and `release_flow` true, `RELEASE_APP_PRIVATE_KEY` of `release`. It SHALL seal a missing secret, or each with `--rotate-release-key`, through `sync_repository_secrets`. The value SHALL come from `--release-key-file` or the credential `github.release_app_private_key`. No output, log record, plan or error SHALL hold it. A missing value SHALL be a person step that names the credential.

#### Scenario: A key from a file
- **WHEN** `--release-key-file` names a file that holds a known test value and `--confirm` runs
- **THEN** gh gets the sealed body on stdin, and neither the output nor the log records nor the argv of a program hold the value

#### Scenario: A release flow with no environment in the baseline
- **WHEN** the rendered file holds no `environments`, `release_flow` is true, only `main` deploys to the environment `release`, which holds no secret, and `--confirm` runs
- **THEN** row 6 seals `RELEASE_APP_PRIVATE_KEY` into the environment `release`

### Requirement: A release environment that is not ready is an agent step
With the release flow, row 6 SHALL seal the release key only into an environment whose custom branch policies are exactly `main` of type `branch`. Else, and with no such environment, row 6 SHALL be `person`, SHALL write nothing, SHALL name the fault and SHALL give the agent step that applies the OpenTofu root, with its command, limit and review. A plan that also runs row 5 SHALL leave row 6 `pending` for an absent environment of the baseline.

#### Scenario: A repository with no release environment
- **WHEN** GitHub has no environment `release` and `--confirm --only 6` runs
- **THEN** row 6 is `person`, its agent step names `devops tf converge`, and the run seals no secret

#### Scenario: An environment that another branch can deploy to
- **WHEN** `release` has no deployment branch policy or one that is not exactly `main`, and `--confirm --only 6 --rotate-release-key` runs
- **THEN** row 6 is `person`, its reason says that the environment does not limit deployment to `main`, and the run seals no secret

#### Scenario: The write of row 5 fails
- **WHEN** the rendered file holds `environments`, `release` limits no branch and GitHub refuses the write of row 5 in a `--confirm` run
- **THEN** row 5 is `failed`, row 6 is `person`, and the run seals no secret

#### Scenario: A plan of a new repository
- **WHEN** the rendered file holds `environments`, GitHub has no environment `release` and `--plan` runs rows 5 and 6
- **THEN** row 6 is `pending` and names the secret that a confirm seals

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
`devops repos onboard --all --plan` SHALL run the plan of each repository of `service.repos`, SHALL print each report, and SHALL exit 1 when any of them has a `pending`, `failed` or `not readable` row. With `--exit-zero`, such a row SHALL not change the exit code, and an error that stops the run SHALL still exit non-zero. The command SHALL refuse `--exit-zero` without `--all`.

#### Scenario: One repository drifts
- **WHEN** `service.repos` holds two repositories and one of them allows merge commits
- **THEN** both reports print, each request is a GET, and the command exits 1

#### Scenario: A drift with --exit-zero
- **WHEN** `--all --plan --exit-zero` runs and a repository allows merge commits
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
Row 10 SHALL keep each required check entry of the live ruleset. It SHALL add each required check of the baseline, of the settings file of the default branch, and of the checks that reported on the template pull request. The check of the baseline excludes each check that the requirement "Row 10 leaves out a baseline check of a removed workflow" leaves out.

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
Row 10 SHALL write one warning line that names the rule and the parameter of each live rule and each live parameter that it keeps because the baseline does not hold it or holds a weaker value. It SHALL write no warning line for a required check that it keeps, because its change line names each required check; the line of a removed workflow is the one exception; a kept live parameter of the required checks rule gets a warning line as any other kept parameter. It SHALL exit 0.

#### Scenario: Warning names the coverage rule
- **WHEN** the live `main` ruleset holds the `code_coverage` rule with `minimum_coverage` set to 90 and the baseline holds no `code_coverage` rule
- **THEN** the output holds one warning line that names `code_coverage` and `minimum_coverage`, the row is `present`, and the command exits 0.

#### Scenario: An unranked parameter stays
- **WHEN** the live `main` ruleset holds a rule parameter that the comparison table does not rank and the baseline does not hold it
- **THEN** the merged ruleset body holds the live parameter, and the output holds one warning line that names the rule and the parameter.

#### Scenario: Equal rulesets give no warning
- **WHEN** the live `main` ruleset equals the baseline ruleset, and no commit removed the workflow of a baseline check
- **THEN** the output holds no warning line, the row is `present`, and the run sends no ruleset write.

#### Scenario: The required checks rule takes no warning
- **WHEN** the live `main` ruleset requires the check `PR title / Semantic PR title` and the baseline does not require it
- **THEN** the merged ruleset body requires that check, no warning line names the required checks rule, and the row is `present`.

### Requirement: Row 10 adds each baseline rule and check that the live ruleset lacks
Row 10 SHALL add each rule of the baseline ruleset, each parameter of a baseline rule, and each required check of the baseline that the live ruleset does not hold, except a check that the requirement "Row 10 leaves out a baseline check of a removed workflow" leaves out.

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

### Requirement: Row 10 leaves out a baseline check of a removed workflow
Row 10 SHALL NOT add a required check of the baseline ruleset when a commit removed from the default branch each rendered workflow that reports it, or, for a repository of `github.leaf_repositories`, when a rendered workflow reports it. Each requirement that adds a baseline check has this exception. Another source SHALL keep a check required. One warning line SHALL name each such check and its cause: `leaves out` for a check not required, else `requires`. A reported check SHALL get no line.

#### Scenario: A removed title workflow
- **WHEN** a commit removed `.github/workflows/pr-title.yml`, whose job `PR title` calls a reusable workflow, the baseline requires `PR title / Semantic PR title` and `K8s`, no other source requires a check, and `--confirm` runs
- **THEN** the ruleset requires `K8s` and not `PR title / Semantic PR title`, and one warning line says that the row leaves out that check, with the commit and the file

#### Scenario: A removed workflow with a job that has no name
- **WHEN** a commit removed a rendered workflow whose job `Lint` has no name, and the baseline requires `Lint`
- **THEN** the ruleset does not require `Lint` from the baseline

#### Scenario: A workflow that the repository holds or never held
- **WHEN** the default branch holds the rendered workflow of a baseline check, or no commit of it ever held that workflow, and `--confirm` runs
- **THEN** the ruleset requires that check, and no warning line names it

#### Scenario: Another source requires the check
- **WHEN** a commit removed the workflows of two baseline checks, the live ruleset requires one and the `github/repository.yaml` of the default branch requires the other
- **THEN** the ruleset requires both, and one warning line for each says that the row requires a check that no rendered workflow reports

#### Scenario: The settings file is the render
- **WHEN** a commit removed the workflow of a baseline check, and the `github/repository.yaml` of the default branch is the render, which requires that check
- **THEN** the ruleset requires the check, and one warning line names it, the commit and the file

#### Scenario: A check run reports the check
- **WHEN** a commit removed the workflow of a baseline check, and a check run of the open template pull request of that name ended `success`
- **THEN** the ruleset requires the check, and no warning line names it

#### Scenario: A dry run of the ruleset row
- **WHEN** `--dry-run --only 10` runs
- **THEN** the reads list the contents of each rendered workflow that reports a baseline check, and the commit history of each missing one

#### Scenario: A leaf repository
- **WHEN** `github.leaf_repositories` holds the repository, the baseline requires `K8s`, `Lint` and `PR title / Semantic PR title`, rendered workflows report only the last two, and `--confirm` runs
- **THEN** the ruleset requires `K8s` of the three, and one warning line for each of the other two names `github.leaf_repositories`

#### Scenario: Another source requires a check of a leaf repository
- **WHEN** `github.leaf_repositories` holds the repository and the live ruleset requires `PR title / Semantic PR title`, which a rendered workflow reports
- **THEN** the ruleset keeps that check, and its warning line says that row 9 does not write the rendered workflow

### Requirement: Row 9 writes no required check of a removed workflow
When row 9 adds `github/repository.yaml`, the file SHALL hold no required check whose each rendered
workflow a commit removed from the default branch. When the removal leaves no required check, row 9
and row 10 SHALL write no required checks rule.

#### Scenario: The repository removed the title workflow
- **WHEN** the default branch lacks `github/repository.yaml`, and a merged commit removed
  `.github/workflows/pr-title.yml`
- **THEN** the settings file on the template branch requires no `PR title / Semantic PR title`

### Requirement: Row 10 requires no result of a feature that the plan lacks
When `GET /repos/<repo>/code-quality/setup` answers 404, row 10 SHALL add no `code_quality` rule
of the baseline, and it SHALL write a warning line that says so.

#### Scenario: The plan has no Code Quality
- **WHEN** the baseline ruleset holds a `code_quality` rule, the live ruleset equals the rest of
  the baseline and GitHub answers 404 for the Code Quality setup
- **THEN** row 10 is `present`, and it warns that the baseline adds no `code_quality`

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

### Requirement: Row 10 treats a moved rule in quality as present
Row 10 of `devops repos onboard` SHALL treat a moved rule as present in `main` when the active ruleset `quality` holds that rule for the same branches as `main` and has no bypass actor, and SHALL plan no change to `main` for that rule.

#### Scenario: Quality ruleset holds code_quality
- **WHEN** an offline test in `tests/github/onboard/test_onboard_rows.py` gives row 10 a baseline `main` ruleset with `code_quality`, a live `main` ruleset without it, and an active `quality` ruleset that holds `code_quality`, covers the same branches as `main`, and has no bypass actor
- **THEN** row 10 plans no change to the `main` ruleset

### Requirement: Row 10 adds a moved rule when quality lacks it
Row 10 SHALL plan to add a moved rule to `main` when no active ruleset `quality` holds that rule for the same branches as `main`.

#### Scenario: Quality ruleset lacks code_quality
- **WHEN** an offline test in `tests/github/onboard/test_onboard_rows.py` gives row 10 a baseline `main` ruleset with `code_quality`, a live `main` ruleset without it, and an active `quality` ruleset that lacks `code_quality`
- **THEN** row 10 plans to add `code_quality` to the `main` ruleset

### Requirement: Row 10 refuses a quality ruleset that does not qualify
Row 10 SHALL NOT treat a moved rule as present when the `quality` ruleset is inactive, covers branches other than those of `main`, or has a bypass actor.

#### Scenario: Quality ruleset has a bypass actor
- **WHEN** an offline test in `tests/github/onboard/test_onboard_rows.py` gives row 10 a baseline `main` ruleset with `code_quality`, a live `main` ruleset without it, and an active `quality` ruleset that holds `code_quality`, covers the same branches as `main`, and has a bypass actor
- **THEN** row 10 plans to add `code_quality` to the `main` ruleset

#### Scenario: Quality ruleset is inactive
- **WHEN** an offline test in `tests/github/onboard/test_onboard_rows.py` gives row 10 a baseline `main` ruleset with `code_quality`, a live `main` ruleset without it, and an inactive `quality` ruleset that holds `code_quality`, covers the same branches as `main`, and has no bypass actor
- **THEN** row 10 plans to add `code_quality` to the `main` ruleset

#### Scenario: Quality ruleset covers different branches
- **WHEN** an offline test in `tests/github/onboard/test_onboard_rows.py` gives row 10 a baseline `main` ruleset with `code_quality`, a live `main` ruleset without it, and an active `quality` ruleset that holds `code_quality`, covers branches other than those of `main`, and has no bypass actor
- **THEN** row 10 plans to add `code_quality` to the `main` ruleset

### Requirement: Row 10 covers each rule that converge moves
Row 10 SHALL apply the `quality` presence check to each rule that `devops tf converge` moves from `main` to `quality`, which includes `code_quality` and `code_coverage`.

#### Scenario: Quality ruleset holds code_coverage
- **WHEN** an offline test in `tests/github/onboard/test_onboard_rows.py` gives row 10 a baseline `main` ruleset with `code_coverage`, a live `main` ruleset without it, and an active `quality` ruleset that holds `code_coverage` for the same branches as `main` with no bypass actor
- **THEN** row 10 plans no change to the `main` ruleset for `code_coverage`

### Requirement: Row 10 keeps its behavior for rules that are not moved
Row 10 SHALL keep its existing `main` ruleset behavior for each rule that `devops tf converge` does not move to `quality`.

#### Scenario: Non-moved rule missing from main
- **WHEN** an offline test in `tests/github/onboard/test_onboard_rows.py` gives row 10 a baseline `main` ruleset with a rule that is not moved to `quality`, and the live `main` ruleset lacks that rule and a qualifying `quality` ruleset holds another rule
- **THEN** row 10 plans to add the non-moved rule to the `main` ruleset

### Requirement: Drift of a plan is a verdict
The command `devops repos onboard` in plan mode SHALL exit 1 through `VerdictExit` when a row is pending, waiting, missing or invalid, so the command metrics record the status `verdict`. It SHALL exit 1 as a command error when a row is failed or not readable, and when a `--confirm` run has a finding.

#### Scenario: Pending row in a plan
- **WHEN** The test `test_a_plan_with_a_pending_row_records_the_status_verdict` in `tests/commands/test_repos_onboard.py` runs a plan on a repository with a changed merge setting
- **THEN** the exit code is 1 and the status is `verdict`

#### Scenario: Row that is not readable
- **WHEN** The test `test_a_plan_with_a_row_that_is_not_readable_records_the_status_error` in `tests/commands/test_repos_onboard.py` runs a plan with no `copier`
- **THEN** the exit code is 1 and the status is `error`

### Requirement: Row 10 leaves out code scanning that the repository cannot have
When `GET /repos/<repo>/code-scanning/default-setup` answers HTTP 403 or 404, row 10 SHALL add no `code_scanning` rule of the baseline, SHALL report `code_scanning` as not available, and SHALL plan no change for that rule. When the probe answers HTTP 200, row 10 SHALL keep the baseline `code_scanning` rule.

#### Scenario: Private repository without code scanning
- **WHEN** the baseline ruleset holds a `code_scanning` rule, the live ruleset equals the rest of the baseline, the repository is private without GitHub Advanced Security, and the default setup probe answers 404
- **THEN** row 10 is `present`, its output names `code_scanning` as not available, its changes hold no `code_scanning` line, and the drift count is 0

#### Scenario: Private repository without code scanning that answers 403
- **WHEN** the baseline ruleset holds a `code_scanning` rule, the live ruleset equals the rest of the baseline, the repository is private without GitHub Advanced Security, and the default setup probe answers 403
- **THEN** row 10 is `present`, its output names `code_scanning` as not available, its changes hold no `code_scanning` line, and the drift count is 0

#### Scenario: Public repository with code scanning
- **WHEN** the baseline ruleset holds a `code_scanning` rule, the live ruleset lacks it, the repository is public, and the default setup probe answers 200
- **THEN** row 10 is `pending` and its changes name the `code_scanning` rule

#### Scenario: Private repository with GitHub Advanced Security
- **WHEN** the baseline ruleset holds a `code_scanning` rule, the live ruleset lacks it, the repository is private with GitHub Advanced Security, and the default setup probe answers 200
- **THEN** row 10 is `pending` and its changes name the `code_scanning` rule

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
