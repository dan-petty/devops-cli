# ci-devcontainer-image Specification

## MODIFIED Requirements

### Requirement: The DevContainer Image workflow runs on a manual dispatch
The workflow `.github/workflows/devcontainer-image.yml` SHALL hold the `workflow_dispatch` trigger only. It SHALL hold
no `pull_request` trigger and no `schedule` trigger, so it starts no job for a pull request and no job for a schedule. A
pull request that changes an input of the devcontainer image SHALL start no job of it, and the published devcontainer
image SHALL keep its scan on a pull request through the job `devcontainer-image-scan` of
`.github/workflows/image.yml`.

#### Scenario: A pull request changes only src
- **WHEN** a person runs `uv run devops gh api 'repos/dan-petty/devops-cli/commits/<head sha>/check-runs?per_page=100' --jq '.check_runs[].name'` for a pull request that changes only files under `src/`
- **THEN** the list holds no `DevContainer Image` check run, and it holds the check run `DevContainer Image Scan`

#### Scenario: A pull request changes an image input
- **WHEN** a person runs `uv run devops gh api 'repos/dan-petty/devops-cli/commits/<head sha>/check-runs?per_page=100' --jq '.check_runs[].name'` for a pull request that changes `.devcontainer/Dockerfile`, for example the digest of the devtools image
- **THEN** the list holds no `DevContainer Image` check run

#### Scenario: A pull request changes the Node.js version
- **WHEN** a person runs `uv run devops gh api 'repos/dan-petty/devops-cli/commits/<head sha>/check-runs?per_page=100' --jq '.check_runs[].name'` for a pull request that changes only `.node-version`, which the build action and the smoke action read
- **THEN** the list holds no `DevContainer Image` check run

#### Scenario: The daily run
- **WHEN** a person reads the `on:` block of `.github/workflows/devcontainer-image.yml` after 04:45 UTC on any day
- **THEN** it holds `workflow_dispatch` only, with no `schedule` key and no `pull_request` key

#### Scenario: The manual run
- **WHEN** a person runs `uv run devops gh api --method POST 'repos/dan-petty/devops-cli/actions/workflows/devcontainer-image.yml/dispatches' -f ref=main`
- **THEN** the job `DevContainer Image` builds the image and starts it as its remote user, and the job `Upload Scan SARIF` uploads the SARIF under the category `trivy-image-devcontainer`

#### Scenario: The workflow passes its checks
- **WHEN** a person runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** both rows pass for `.github/workflows/devcontainer-image.yml`

### Requirement: A pull request scans the published DevContainer image
The job `devcontainer-image-scan` of `.github/workflows/image.yml` SHALL start together with the image jobs of that workflow: on a pull request to `main` that changes one of its `on.pull_request.paths`, and on a manual dispatch. It SHALL scan `ghcr.io/<repository>/devcontainer:latest` with `.github/actions/image-scan` under the category `trivy-image-devcontainer`, the exit code `0` and a `timeout-minutes` above 3 on that step.

#### Scenario: A pull request that changes only src uploads one analysis
- **WHEN** a person runs `uv run devops gh api 'repos/dan-petty/devops-cli/code-scanning/analyses?ref=refs/pull/<n>/merge&tool_name=Trivy&per_page=100' --jq '[.[] | select(.category=="trivy-image-devcontainer" and .commit_sha=="<head sha>")] | length'` for a pull request that changes only files under `src/`
- **THEN** the command prints `1`, because code scanning keeps the analyses of a pull request under the merge ref and each push can add one analysis, so the proof selects the analysis of the current head by `commit_sha`

#### Scenario: A pull request that changes a devcontainer input that is an image input uploads one analysis
- **WHEN** a person runs `uv run devops gh api 'repos/dan-petty/devops-cli/code-scanning/analyses?ref=refs/pull/<n>/merge&tool_name=Trivy&per_page=100' --jq '[.[] | select(.category=="trivy-image-devcontainer" and .commit_sha=="<head sha>")] | length'` for a pull request that changes only `pyproject.toml` and `uv.lock`
- **THEN** the command prints `1`, because code scanning keeps the analyses of a pull request under the merge ref and each push can add one analysis, so the proof selects the analysis of the current head by `commit_sha`

#### Scenario: A pull request that changes only a devcontainer input starts no scan
- **WHEN** a person runs `uv run devops gh api 'repos/dan-petty/devops-cli/commits/<head sha>/check-runs?per_page=100' --jq '.check_runs[].name'` for the head of a pull request that changes only `.devcontainer/Dockerfile`
- **THEN** the list holds no `DevContainer Image Scan` check run and no `Trivy` check run, so no `Trivy` check ends `neutral` with `configurations not found`

#### Scenario: The manual run on main uploads the category
- **WHEN** a person runs `uv run devops gh api --method POST 'repos/dan-petty/devops-cli/actions/workflows/image.yml/dispatches' -f ref=main`, and reads the analyses of `refs/heads/main` for the tool `Trivy`
- **THEN** the newest analysis of the category `trivy-image-devcontainer` has a `created_at` after the dispatch

#### Scenario: A pull request with no image input uploads nothing
- **WHEN** a person runs `uv run devops gh api 'repos/dan-petty/devops-cli/commits/<head sha>/check-runs?per_page=100' --jq '.check_runs[].name'` for the head of a pull request that changes only files under `docs/`
- **THEN** the list holds no `DevContainer Image Scan` check run

#### Scenario: The run stays under the limit of AGENTS.md rule 5
- **WHEN** a person reads the run of `Image` of a pull request that changes an image input
- **THEN** the job `DevContainer Image Scan` ends in less than 5 minutes plus 1 minute, and its log shows the step `Scan the DevContainer Image`

#### Scenario: The scan starts together with the image jobs
- **WHEN** a person runs `uv run devops gh api 'repos/dan-petty/devops-cli/commits/<head sha>/check-runs?per_page=100' --jq '.check_runs[].name'` for the head of a pull request that changes only files under `src/`
- **THEN** the list holds `Service Image / Image`, `Runner Image / Image` and `DevContainer Image Scan`

## REMOVED Requirements

### Requirement: The pull request scan takes the permissions it uses
**Reason**: Its scenario "The workflow paths match the image inputs of image.yml" compares two lists of paths, and `image.yml` holds the one list that is left (#11419). The requirement "The pull request scan holds three permissions and skips a release pull request" holds the other rules.
**Migration**: Read the paths in `on.pull_request.paths` of `.github/workflows/image.yml`.

## ADDED Requirements

### Requirement: The pull request scan holds three permissions and skips a release pull request
The job `devcontainer-image-scan` SHALL hold `contents: read`, `packages: read` and `security-events: write` and no other permission, and SHALL run no step for a branch of this repository whose name starts with `release-please--`. The job skips with a job `if`, so GitHub can still list a run of the workflow for that branch, with the job skipped.

#### Scenario: The release pull request runs no step
- **WHEN** a person runs `uv run devops gh api 'repos/dan-petty/devops-cli/actions/workflows/image.yml/runs?per_page=100' --jq '[.workflow_runs[] | select((.head_branch | startswith("release-please--")) and .conclusion != "skipped")] | length'`
- **THEN** the command prints `0`

#### Scenario: The workflow passes its checks
- **WHEN** a person runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** both rows pass for `.github/workflows/image.yml`
