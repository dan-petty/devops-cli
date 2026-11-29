## ADDED Requirements

### Requirement: Checkout and branch on the tree
An environment tree that `resolve_environment` takes from an `infra.repos` checkout SHALL carry the checkout path and its active branch.

#### Scenario: Tree from an infra checkout
- **WHEN** `resolve_environment` takes the tree from the checkout of an entry of `settings.infra.repos` whose branch `main` is checked out
- **THEN** the returned tree names the checkout path and the branch `main`

### Requirement: Read warns on a stale checkout
A command that only reads an `infra.repos` checkout SHALL warn when the checkout is behind the upstream branch that it last fetched.

#### Scenario: Two commits behind upstream
- **WHEN** the local branch is two commits behind `origin/main` and `resolve_environment` is called with no `write` flag
- **THEN** it returns the tree and writes to stderr a warning that names the checkout, the branch, the count `2`, and the fix `git -C <checkout> pull --ff-only`

### Requirement: Read warns on a dirty checkout
A command that only reads an `infra.repos` checkout SHALL warn when the checkout holds uncommitted changes.

#### Scenario: One modified and one untracked file
- **WHEN** the checkout holds one modified tracked file and one untracked file and `resolve_environment` is called with no `write` flag
- **THEN** the warning names the checkout, the branch, the count `2` of changed files, and the fix `git -C <checkout> stash --include-untracked`

### Requirement: Write refuses a stale checkout
A command that writes to the cluster MUST refuse an `infra.repos` checkout that is behind its upstream or holds uncommitted changes.

#### Scenario: Write on a stale checkout
- **WHEN** `resolve_environment` is called with `write=True` for a checkout that is two commits behind its upstream
- **THEN** it raises `ConfigurationError` with the key `infra.repos`, and the message names the checkout and `git -C <checkout> pull --ff-only`

### Requirement: Bare flag with a worktree
The check MUST treat a checkout with `core.bare=true` and a worktree as unusable and MUST name `git -C <checkout> config core.bare false`.

#### Scenario: Bare clone with a worktree
- **WHEN** the checkout has `core.bare=true` and its files are on disk
- **THEN** a read writes the warning with `git -C <checkout> config core.bare false`, and a write raises `ConfigurationError` with the same text

### Requirement: Local data only
The check MUST read local git data only and MUST make no network request.

#### Scenario: Unreachable origin
- **WHEN** the checkout's `origin` URL is `https://example.invalid/env.git` and its `origin/main` ref is two commits ahead of the local branch
- **THEN** the check reports two commits behind, every recorded git call passes `local_read=True`, and no request reaches that URL

### Requirement: Writing commands ask for a write tree
Every command that changes the cluster MUST resolve its environment tree with `write=True` unless it runs as a dry run or a plan.

#### Scenario: Each writing command on a stale checkout
- **WHEN** `devops argo cd apps bootstrap-gitops`, `devops k8s deploy-stack`, `devops k8s teardown-stack`, `devops k8s bootstrap`, `devops k8s ollama prune`, `devops k8s push-secrets`, `devops k8s bootstrap-mattermost --push-secrets`, or `devops grafana dashboards sync` runs without a dry run or plan on a checkout that is two commits behind its upstream
- **THEN** each command exits 1 with the message that names the checkout and `git -C <checkout> pull --ff-only`, and no Kubernetes request is recorded

### Requirement: Dry run warns and does not refuse
A dry run or a plan of a writing command MUST warn on a stale checkout and MUST NOT refuse it.

#### Scenario: Dry run of a writing command
- **WHEN** `devops argo cd apps bootstrap-gitops --dry-run` runs on a checkout that is two commits behind its upstream
- **THEN** the command prints the warning and exits 0 with its plan
