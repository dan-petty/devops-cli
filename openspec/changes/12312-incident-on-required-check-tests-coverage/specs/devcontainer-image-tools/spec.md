## ADDED Requirements

### Requirement: Every reference of the devtools image names one tag and digest
The `FROM ghcr.io/dan-petty/devtools` lines of `.devcontainer/Dockerfile` and `Dockerfile`, each `container.image` of a workflow, and the digest that `.github/actions/devtools-commands` reads from `.devcontainer/Dockerfile` SHALL name the same tag and digest. The copy action SHALL restore the commands from its cache or build the `devtools-bin` stage from that digest.

#### Scenario: The references name one tag and digest
- **WHEN** `git grep -n -E 'ghcr\.io/dan-petty/devtools:[^@ ]+@sha256:[0-9a-f]{64}' -- Dockerfile .devcontainer/Dockerfile .github/workflows` runs
- **THEN** every line names the same `ghcr.io/dan-petty/devtools:<tag>@sha256:<digest>` reference as the `FROM` line of `.devcontainer/Dockerfile`

#### Scenario: The workflows pass their validators
- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual` and `uv run pre-commit run zizmor --all-files --hook-stage manual` run on the branch
- **THEN** both exit 0 and report no finding for the six changed files or `.github/actions/devtools-commands/action.yml`

#### Scenario: The required check passes after the merge
- **WHEN** `uv run devops gh api 'repos/dan-petty/devops-cli/commits/main/check-runs?per_page=100' --jq '.check_runs[] | select(.name == "Tests & Coverage") | .conclusion'` runs after the merge and the checks of `main` complete
- **THEN** it prints `success`, and the six shard jobs complete the step `Copy promtool and kubectl from the devtools image`
