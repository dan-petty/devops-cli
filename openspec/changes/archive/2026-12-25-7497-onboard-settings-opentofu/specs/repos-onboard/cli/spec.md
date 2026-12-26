## MODIFIED Requirements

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

### Requirement: A confirm writes only the differences
With `--confirm`, each row SHALL write only the values that differ from the baseline. A second `--confirm` on the repository that the first one onboarded SHALL send no write and SHALL exit 0. A run after a failed write SHALL go on from the live state.

#### Scenario: Two confirmed runs
- **WHEN** `--confirm` runs two times on a repository of the fake GitHub that holds no file of the template and no setting of the rows, and its template pull request merges between the runs
- **THEN** the first run sends the writes of the routes, and the second run sends only GET requests and exits 0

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

### Requirement: Once-only steps print one time per run
When running over more than one repository, `devops repos onboard` SHALL print each once-only person step once after the last report with the waiting repository count, and the private key step MUST state that one command serves each later repository.

#### Scenario: Two repositories wait for once-only steps
- **WHEN** `devops repos onboard --all --plan` runs over two repositories whose environment `release` holds no `RELEASE_APP_PRIVATE_KEY`, and no release key is set
- **THEN** the output prints the step of the private key once after the last report with count 2 and states one command serves each later repository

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

### Requirement: Drift of a plan is a verdict
The command `devops repos onboard` in plan mode SHALL exit 1 through `VerdictExit` when a row is pending, waiting, missing or invalid, so the command metrics record the status `verdict`. It SHALL exit 1 as a command error when a row is failed or not readable, and when a `--confirm` run has a finding.

#### Scenario: Pending row in a plan
- **WHEN** The test `test_a_plan_with_a_pending_row_records_the_status_verdict` in `tests/commands/test_repos_onboard.py` runs a plan on a repository with immutable releases off
- **THEN** the exit code is 1 and the status is `verdict`

#### Scenario: Row that is not readable
- **WHEN** The test `test_a_plan_with_a_row_that_is_not_readable_records_the_status_error` in `tests/commands/test_repos_onboard.py` runs a plan with no `copier`
- **THEN** the exit code is 1 and the status is `error`

## REMOVED Requirements

### Requirement: The baseline comes from the template at one ref
**Reason**: The baseline no longer holds `github/repository.yaml` or its schema, so the schema scenario has no subject.
**Migration**: The requirement "The baseline is the rendered template at one ref".

### Requirement: The preflight stops a confirm
**Reason**: The command has no create row, so the preflight no longer checks the scopes of a create.
**Migration**: The requirements "The preflight stops a confirm before the first write" and "A missing repository goes to OpenTofu".

### Requirement: The settings rows follow the baseline
**Reason**: The root of OpenTofu holds the repository, the vulnerability alerts and the workflow permissions, so rows 2 and 3 no longer compare them.
**Migration**: The requirement "The security row writes only what the provider cannot hold", and "An OpenTofu root holds each setting that the provider can hold" of `github-settings-opentofu`.

### Requirement: The create row runs with create only
**Reason**: `github_repository` of a root of OpenTofu creates the repository after the merge and the run of `devops tf converge` (ADR 0041, ADR 0046).
**Migration**: The requirement "A missing repository goes to OpenTofu" sends a missing repository to the root. The capability `github-settings-opentofu` holds the repository.

### Requirement: The release environment and its variable
**Reason**: `github_repository_environment`, `github_repository_environment_deployment_policy` and `github_actions_environment_variable` of the root hold the environment `release`, its branch policy and `RELEASE_APP_CLIENT_ID`.
**Migration**: The requirement "An OpenTofu root holds each setting that the provider can hold" of `github-settings-opentofu`.

### Requirement: The ruleset requires the reported and the declared checks
**Reason**: `github_repository_ruleset` of the root holds the `main` ruleset, and `repositories.yaml` of the root declares each required check. No check comes from the check runs of a pull request (#7318, #7476, #7489).
**Migration**: The requirement "An OpenTofu root holds each setting that the provider can hold" of `github-settings-opentofu`.

### Requirement: A key that the reply does not hold is not readable
**Reason**: Rows 2 and 10 no longer compare the repository or the `main` ruleset. The provider reads them, and the token of a plan must read the merge settings (upstream #3382).
**Migration**: The requirement "An OpenTofu root holds each setting that the provider can hold" of `github-settings-opentofu`.

### Requirement: Row 10 refuses a repository file that does not load
**Reason**: The command reads no `github/repository.yaml`. The module types and the key check of the root check the facts of each repository.
**Migration**: The requirement "An OpenTofu root holds each setting that the provider can hold" of `github-settings-opentofu`.

### Requirement: A skipped check run adds no required check
**Reason**: No row derives a required check from a check run.
**Migration**: `repositories.yaml` of the root declares each required check.

### Requirement: A matrix leg gives way to its job name
**Reason**: No row derives a required check from a check run.
**Migration**: `repositories.yaml` of the root declares each required check.

### Requirement: Row 9 reads the checks of the open template pull request
**Reason**: Row 10 takes no check name from row 9. Row 9 still waits for the checks of its head, as the requirement "The template pull request adds the missing files" says.
**Migration**: `repositories.yaml` of the root declares each required check.

### Requirement: Row 10 keeps each live rule and stricter threshold
**Reason**: Row 10 writes no `main` ruleset. The first entry of each repository in `repositories.yaml` copies its live values, and a plan shows each change of a threshold before the owner applies it.
**Migration**: The requirement "An OpenTofu root holds each setting that the provider can hold" of `github-settings-opentofu`.

### Requirement: Row 10 keeps each live required check
**Reason**: Row 10 writes no `main` ruleset.
**Migration**: The requirement "An OpenTofu root holds each setting that the provider can hold" of `github-settings-opentofu`.

### Requirement: Row 10 ranks each live parameter of the required checks rule
**Reason**: Row 10 writes no `main` ruleset.
**Migration**: The requirement "An OpenTofu root holds each setting that the provider can hold" of `github-settings-opentofu`.

### Requirement: Row 10 names each live setting that it keeps
**Reason**: Row 10 writes no `main` ruleset. The plan names each attribute that changes.
**Migration**: The requirement "An OpenTofu root holds each setting that the provider can hold" of `github-settings-opentofu`.

### Requirement: Row 10 adds each baseline rule and check that the live ruleset lacks
**Reason**: Row 10 writes no `main` ruleset.
**Migration**: The requirement "An OpenTofu root holds each setting that the provider can hold" of `github-settings-opentofu`.

### Requirement: Row 10 names each differing ruleset key and rule type
**Reason**: Row 10 writes no `main` ruleset, so it compares no rule of it. The plan of the root names each attribute that differs.
**Migration**: The requirement "An OpenTofu root holds each setting that the provider can hold" of `github-settings-opentofu`.

### Requirement: Client ID read from the template repository
**Reason**: The root holds the variable `RELEASE_APP_CLIENT_ID` of the environment `release`, and the setting `github.release_app_client_id` is deleted.
**Migration**: The requirement "An OpenTofu root holds each setting that the provider can hold" of `github-settings-opentofu`.

### Requirement: Row 10 leaves out a baseline check of a removed workflow
**Reason**: No row writes a required check. The entry of the repository in the root names each one.
**Migration**: The requirement "An OpenTofu root holds each setting that the provider can hold" of `github-settings-opentofu`.

### Requirement: Row 9 writes no required check of a removed workflow
**Reason**: Row 9 no longer edits the settings file of the render, because no row reads it.
**Migration**: The requirement "An OpenTofu root holds each setting that the provider can hold" of `github-settings-opentofu`.

### Requirement: Row 10 requires no result of a feature that the plan lacks
**Reason**: Row 10 adds no rule to `main`. It creates no ruleset `quality` when GitHub answers 404 for the Code Quality setup.
**Migration**: The requirement "Row 10 creates the quality ruleset only".

### Requirement: Row 10 treats a moved rule in quality as present
**Reason**: Row 10 writes no `main` ruleset, so it compares no rule of it.
**Migration**: The requirement "Row 10 creates the quality ruleset only".

### Requirement: Row 10 adds a moved rule when quality lacks it
**Reason**: Row 10 writes no `main` ruleset, so it compares no rule of it. It keeps each ruleset `quality` that exists.
**Migration**: The requirement "Row 10 creates the quality ruleset only".

### Requirement: Row 10 refuses a quality ruleset that does not qualify
**Reason**: Row 10 keeps each ruleset `quality` that exists. `devops tf converge` checks its branches and its bypass actors before a move.
**Migration**: The capability `tf-github-agent-guard`.

### Requirement: Row 10 covers each rule that converge moves
**Reason**: Row 10 writes no `main` ruleset, so it compares no rule of it. A `main` that still holds a moved rule waits for `devops tf converge`.
**Migration**: The requirement "Row 10 creates the quality ruleset only".

### Requirement: Row 10 keeps its behavior for rules that are not moved
**Reason**: Row 10 writes no `main` ruleset, so it compares no rule of it.
**Migration**: The requirement "The main ruleset holds only rules of the provider" of `github-settings-opentofu`.

### Requirement: Row 10 leaves out code scanning that the repository cannot have
**Reason**: The entry of the repository in the root turns the code scanning rule on or off.
**Migration**: The requirement "An OpenTofu root holds each setting that the provider can hold" of `github-settings-opentofu`.

### Requirement: A release environment that is not ready is an agent step
**Reason**: Row 5 is deleted, so no plan and no write of row 5 goes before row 6.
**Migration**: The requirement "An unready release environment is an agent step".

## ADDED Requirements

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
