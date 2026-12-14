# Proposal: #9937

## Why

Issue #9937: Renovate template updates (#9815) have failed since `dan-petty/github-workflows` `v0.18.0` because `.github/workflows/pre-commit.yml` failed on local `.venv` hooks that `CI Quality Gate / Static Analysis` already runs, and `.github/workflows/private-data.yml` ran with no `gitleaks-config` input. `dan-petty/github-workflows` `v0.19.0` adds `pre_commit_workflow` and `gitleaks_config`, and #9932 added `$/` self-repository workflow support.

## What Changes

- Add `.github/gitleaks-private-data.toml` extending `.workflow-source/.gitleaks.toml` with targeted allowlists for `devops-cli`'s synthetic test fixtures, archived change folders, changelog, and documented cloud-metadata/homelab/Minikube defaults, leaving `.gitleaks.toml` intact for local pre-commit and `devops scan report`.
- Update the Copier repository template to `dan-petty/github-workflows` `v0.19.0` with `gitleaks_config: .github/gitleaks-private-data.toml` and `pre_commit_workflow: false`, updating `.copier-answers.yml`, `.github/labels.yml`, `.github/workflows/release.yml`, `github/repository.yaml`, and adding `.github/workflows/labels.yml` and `.github/workflows/private-data.yml`.
- No spec delta (`skip_specs: true`): CI workflow and template configuration only, no runtime CLI behavior changes. Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- `Private-data guard / Scan` runs and passes on pull requests using the shared `v0.19.0` rules plus `devops-cli`'s targeted allowlists.
- Future Renovate updates to `dan-petty/github-workflows` keep `pre_commit_workflow: false` and `gitleaks_config: .github/gitleaks-private-data.toml`, unblocking #9815.

## Feasibility

Confirmed on 2026-12-14 on `origin/main` in worktree `w-9937`:

- `copier update --vcs-ref v0.19.0 --skip-answered --defaults --data gitleaks_config=.github/gitleaks-private-data.toml --data pre_commit_workflow=false` applied cleanly with no conflicts.
- `actionlint`, `zizmor --offline .github/`, and `v0.19.0`'s `scripts/private-data-scan.sh dir .` with `GITLEAKS_CONFIG=.github/gitleaks-private-data.toml` all exited 0 with `no leaks found`.

## Existing Tool Considered

Copier (MIT) and gitleaks (MIT) through `dan-petty/github-workflows` `v0.19.0`, which this repository already uses. No custom code is added or deleted.
