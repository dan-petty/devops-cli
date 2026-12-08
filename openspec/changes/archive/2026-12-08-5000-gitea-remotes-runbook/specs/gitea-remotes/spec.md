## ADDED Requirements

### Requirement: Live verification runbook in the repos docs
The repository SHALL hold `docs/repos/gitea-remotes.md` defining all nine live Gitea remote checks, their commands, expected pass results, failure diagnostics, and the owner keyring prerequisite (`devops config set gitea.token`) before an agent posts live verification output from the devcontainer after merge.

#### Scenario: Docs check and manual docs-check hook accept the runbook
- **WHEN** `uv run --no-sync devops docs check` and `uv run pre-commit run docs-check --hook-stage manual --all-files` run with `docs/repos/gitea-remotes.md` present
- **THEN** both checks exit 0 and every referenced `devops` command exists in the CLI command tree
