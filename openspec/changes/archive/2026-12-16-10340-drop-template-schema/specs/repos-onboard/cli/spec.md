## MODIFIED Requirements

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

### Requirement: The settings rows follow the baseline
Row 2 SHALL compare `has_issues: true` and the `repository` body of the baseline, if any, with `GET /repos/<repo>` and SHALL send one `PATCH` with the keys that differ. Row 3 SHALL compare each of `vulnerability_alerts`, `private_vulnerability_reporting`, `immutable_releases`, `code_scanning_default_setup` and `actions_workflow_permissions` that the baseline holds. A `security_and_analysis` key that the live answer lacks, and a default setup that answers 403 or 404, SHALL be `not available`.

#### Scenario: Merge commits are on
- **WHEN** the repository allows merge commits and `--confirm` runs
- **THEN** one `PATCH /repos/<repo>` holds `allow_merge_commit: false` and no key that matches

#### Scenario: A commit message that drifts
- **WHEN** only the squash commit message of the repository differs and `--confirm` runs
- **THEN** the `PATCH` holds the message and its title, because GitHub requires the title with the message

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

## ADDED Requirements

### Requirement: A release environment that is not ready is an agent step
With `release_flow` true and no environment in the baseline, row 6 SHALL seal only into an environment `release` with custom branch policies that are exactly `main` of type `branch`. Else, and when GitHub has no `release`, row 6 SHALL be `person`, SHALL write nothing, SHALL name the fault and SHALL give the agent step that applies the OpenTofu root, with its command, limit and review.

#### Scenario: A repository with no release environment
- **WHEN** the rendered file holds no `environments`, `release_flow` is true, GitHub has no environment `release` and `--confirm` runs
- **THEN** row 6 is `person`, its agent step names `devops tf converge`, and the run seals no secret

#### Scenario: An environment that another branch can deploy to
- **WHEN** the rendered file holds no `environments`, `release_flow` is true, `release` has no deployment branch policy or one that is not exactly `main`, and `--confirm --rotate-release-key` runs
- **THEN** row 6 is `person`, its reason says that the environment does not limit deployment to `main`, and the run seals no secret
