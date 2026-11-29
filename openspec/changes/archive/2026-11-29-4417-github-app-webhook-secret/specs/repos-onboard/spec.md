# repos-onboard Delta Specification

## REMOVED Requirements

### Requirement: The webhook row writes the hook and keeps its secret
**Reason**: Per-repository webhooks and `service.webhook_secrets` are replaced by one GitHub App webhook (`GET /app/hook/config`).

### Requirement: The step of a withheld secret says why
**Reason**: Per-repository webhook secrets and `service.webhook_secrets` are replaced by one GitHub App webhook secret.

### Requirement: The webhook secret write needs the Service row
**Reason**: Row 12 no longer writes per-repository `/repos/{repo}/hooks` secrets.

## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: The webhook row checks the App webhook config
Row 12 SHALL read `GET /app/hook/config` with the Service App JWT when `service.webhook_url` differs from its default, and SHALL be `present` when the App webhook is configured for `service.webhook_url` with `content_type == "json"`. Otherwise row 12 SHALL be `person` (or `not_readable` if GitHub cannot be read), and it MUST NOT create or patch `/repos/<owner>/<name>/hooks` or write `service.webhook_secrets`.

#### Scenario: App webhook already configured
- **WHEN** `GET /app/hook/config` returns `service.webhook_url` and `content_type == "json"`
- **THEN** row 12 is `present`, no `/repos/<owner>/<name>/hooks` write is sent, and no `service.webhook_secrets` keyring entry is written

#### Scenario: Default webhook URL
- **WHEN** `service.webhook_url` still holds its default value
- **THEN** row 12 is `person` naming `service.webhook_url` and sends no hook request
