---
status: accepted
date: 2026-12-06
decision-makers: [owner]
issue: 8235
supersedes: ["0015"]
body-hash: 1f07400fdf9b806f29522b8c17a25b674d2608c0787bc89f2ea5a6564bf7899f
---

# GitHub App token sets and write guards

The personal account owns GitHub App `devops-cli-service`, which roadmap jobs and cluster workflows act as ([ADR 0016](0016-labels-hold-the-roadmap-items-fields.md) keeps roadmap state in labels and milestones without an organization board). [ADR 0015](0015-roadmap-jobs-act-as-a-github-app-on-the-personal-account.md) recorded the initial single-token design before phase scopes, the Service onboard round, the nightly drift check, and App webhook deliveries were added.

## Decision

- **Personal-account App and private key selection.** The personal account keeps repositories without creating an organization. A process whose environment holds `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` acts as `devops-cli-service`; a workstation leaves that key in the OS keyring (`devops config set --from-file`) so workstation runs keep the person's `gh` login. `service.github_app.app_id`, `service.github_app.installation_ids`, and `service.github_app.slug` come from ConfigMap `devops-cli-config`.
- **Private key storage.** The App private key is never a GitHub Actions secret: it stays in Kubernetes Secret `devops/devops-cli` and the workstation OS keyring.
- **Token minting and caching per permission set.** `gidgethub` signs a JWT and exchanges it at `POST /app/installations/<id>/access_tokens` (one-hour TTL, renewed with under ten minutes remaining). Each `gh` and `git` child receives its token as `GH_TOKEN` (via `gh auth git-credential`). Each permission set keeps its own token per phase scope, while the quota ledger and session stay keyed per installation. If an installation lacks a requested permission, GitHub returns HTTP 422 and the error lists all requested permissions.
- **Token sets in force.**
  - **Roadmap jobs** (`CONST_GITHUB_APP_TOKEN_PERMISSIONS`): `issues`, `pull_requests`, `contents`, and `workflows` write; `checks`, `actions`, and `metadata` read; scoped to `service.github_app.token_repository` on runner Jobs.
  - **Service metrics** (`CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS`, tokens naming no repository): adds `repository_hooks: read` and `administration: read` for hook deliveries and repository traffic.
  - **Drift check** (`CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`): `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` plus `contents: write` (GitHub requires Contents write on `Get a repository` for merge settings) and `administration: write` (GitHub requires Administration write for ruleset `bypass_actors` and Code Quality setup).
  - **Onboard round** (`CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS`, phase scope): drift set plus `issues: write`, `pull_requests: write`, and `workflows: write`; asks for `administration: write` for the same read fields while sending only label, issue, and draft pull request writes.
  - **`prepare` phase** (`CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS`): `actions`, `checks`, `contents`, `pull_requests` read and `issues: write`.
  - **`publish` phase** (`CONST_GITHUB_APP_PUBLISH_TOKEN_PERMISSIONS`): `actions`, `checks`, `metadata` read and `contents`, `issues`, `pull_requests` write, adding `workflows: write` only when the merged plan changes a workflow file.
- **Write guards.** `RouteWriter` executes only REST methods/paths and GraphQL mutations registered in its route table (`ROUTES`). `devops repos onboard` sends no write without `--confirm`; `--plan` prints planned writes and changes nothing.
- **Webhooks and bot identity.** The Service receives App webhook deliveries verified with `service.github_app.webhook_secret`, acts as `<slug>[bot]` (`<id>+<login>@users.noreply.github.com` commits), and refuses webhook deliveries sent by that login.
- **Human merge gate.** Environment branch policies protect Action secrets from workflow pushes; only a person merges a pull request.

## Considered Options

- **Move repositories and board to an organization**: rejected by owner; irreversible and changes repository and image paths.
- **New machine account with a classic token**: rejected; GitHub suspended the prior machine account and classic tokens cross every repository.
- **Fine-grained personal access token**: rejected; lacks personal board access and acts as a person instead of separating bot writes.
- **Select the App from settings alone**: rejected; workstations hold settings to render ConfigMaps and would act as the bot by mistake.
- **Fall back to the App when `gh` has no login**: rejected; an expired workstation login would silently act as the bot.

## Consequences

- Each workload requests only the minimum permission set required for its phase or job while `service.github_app.installation_ids` supports multi-owner installations.
- Drift and onboard tokens hold `administration: write` on the token grant for GitHub API read visibility, bounded offline and live by `RouteWriter`, `--plan`, and `--confirm`.
- Because `service.github_app.private_key` can mint any token granted on the App, rotating a leaked key or narrowing installation grants requires a person.

## Status History

- 2026-12-11: Fact out of date: the Service App also mints `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` for the read-only token of the init container of the roadmap-resolve pod (#8884).
- 2026-12-12: Fact out of date: the pages-health step mints only `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS`. This set adds `pages: read` for a private repository and holds `pull_requests: read` for the intake duplicate check (#8889).
- 2026-12-12: Fact out of date: CronJob roadmap-incident mints the Service set and the metrics set, not a minimum set of its own (#9469).
- 2026-12-14: Fact out of date: the docs-audit step mints only `row_token_permissions(ServiceRow.DOCS_AUDIT)` and `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS` (#9536).
- 2026-12-14: Fact out of date: the Service metrics set has no `repository_hooks: read` (#7038).
- 2026-12-14: Fact out of date: the incident step mints only `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS`, with `contents: write` so GitHub keeps the labels and the assignee of the issue POST (#9554).
- 2026-12-25: Fact out of date: a refine Job also mints a token that names another `service.repos` repository, with the refine row permissions, to file a deferred part there (#11230).
- 2026-12-29: Fact out of date: `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` also holds `actions: read` for the failed job read and the job log read of the incident step, which GitHub answers with HTTP 403 in a private repository without it (#12082).
