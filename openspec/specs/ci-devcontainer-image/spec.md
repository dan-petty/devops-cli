# ci-devcontainer-image Specification

## Purpose
The DevContainer Image check proves that the devcontainer image builds and starts as its remote user. It runs where an image input changes, and daily for all other changes, so that a push to a pull request that changes only the CLI source does not wait for it.

## Requirements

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

### Requirement: The image actions use the Dev Containers CLI of the devtools image
The build action SHALL build the image with the Dev Containers CLI of the `devcontainers-cli` stage of `.devcontainer/Dockerfile`, and the smoke action SHALL start it with the CLI of the image that it starts. The step that calls the smoke action SHALL have `timeout-minutes`.

#### Scenario: A pull request run of the DevContainer Image job
- **WHEN** the `DevContainer Image` workflow runs on a pull request
- **THEN** the job exits with code 0 in less than 6 minutes, and its log shows the step `Copy the Dev Containers CLI from the devtools image`

#### Scenario: The workflows pass their checks
- **WHEN** a person runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** both rows pass for `devcontainer-image.yml`, `publish.yml` and the two actions

### Requirement: Base stage without the project
The `.devcontainer/Dockerfile` SHALL define a `base` stage that holds the base image, the tools and the dependencies, and SHALL keep the project package and its install out of that stage.

#### Scenario: The base stage builds without the project
- **WHEN** a person runs `docker buildx build --target base --load -t devcontainer-base -f .devcontainer/Dockerfile .`
- **THEN** the build succeeds and `docker run --rm --entrypoint python devcontainer-base -c 'import devops_cli'` exits non-zero

### Requirement: Project stage on the base image
The `.devcontainer/Dockerfile` SHALL define a `project` stage that starts `FROM ${BASE_IMAGE}` and SHALL put the project `COPY` and its install in that stage.

#### Scenario: The project stage builds on a base image
- **WHEN** a person runs `docker buildx build --target project --build-arg BASE_IMAGE=devcontainer-base --load -t devcontainer-project -f .devcontainer/Dockerfile .`
- **THEN** the build succeeds and `docker run --rm --entrypoint devops devcontainer-project --version` exits zero

### Requirement: Action builds the Feature image first
The `.github/actions/devcontainer-image/action.yml` SHALL run the Dev Containers CLI build with the `base` target, push the Feature image by digest, and run `docker buildx build --target project --build-arg BASE_IMAGE=<feature digest>` after that build.

#### Scenario: The action runs the Feature build before the project build
- **WHEN** a person runs the `DevContainer Image` job with `workflow_dispatch` on the changed branch
- **THEN** the job succeeds, the Feature build step completes before the project build step, and the smoke step starts the digest of the project build

### Requirement: Project build keeps push-by-digest and metadata
The project build SHALL push with `push-by-digest=true` and SHALL write the final digest to a metadata file that the action reads for its `digest` output.

#### Scenario: The action reads the final digest from the metadata file
- **WHEN** the `DevContainer Image` job runs on a pull request that changes `.github/actions/devcontainer-image/**`
- **THEN** the `image` step output equals the `containerimage.digest` value in the project build metadata file, and the push uses `push-by-digest=true`

### Requirement: Release tags the smoke-tested project digest
`publish.yml` SHALL pass the digest of the project build to the smoke test, the attestation and the tag, and SHALL NOT tag the Feature build digest.

#### Scenario: The release tags the smoke-tested project digest
- **WHEN** a person runs `docker buildx imagetools inspect ghcr.io/dan-petty/devops-cli/devcontainer:<release-tag> --format '{{json .Manifest}}'` after a release
- **THEN** the tag resolves to the digest that the `Publish / Smoke-Test DevContainer Image` job started and the `Publish / Attest & Tag DevContainer Image` job attested

### Requirement: Feature build keeps the registry cache
The action SHALL pass `cache-from` to both builds and `cache-to` to the Feature build, so a release that changes only `src/` reads the Feature layers from the registry cache.

#### Scenario: A source-only release reads the Feature layers from the cache
- **WHEN** the `Build DevContainer Image` job runs on a release that changes only files under `src/` with the registry cache populated
- **THEN** the Feature build reports a cache hit for the Feature layers and the job completes in under 5 minutes plus 1 minute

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

### Requirement: The Dev Containers CLI build keeps its own registry cache
The action SHALL give the `cache-from-cli` input to the `docker buildx build` of the `devcontainers-cli` stage and the
`cache-to-cli` input to that same build. `devcontainer-image.yml` SHALL pass `cache-from-cli` of
`type=registry,ref=ghcr.io/${{ github.repository }}/devcontainer:buildcache-cli` and no cache write. `publish.yml`
SHALL pass that read and a `cache-to-cli` of the same ref with `mode=max`.

#### Scenario: A pull request run reads the CLI cache and writes none
- **WHEN** `uv run devops gh run view <run_id> --log` reads the log of a `pull_request` run of `DevContainer Image`
  that follows a release which wrote the cache
- **THEN** the log shows the import of `ghcr.io/dan-petty/devops-cli/devcontainer:buildcache-cli` in the step
  `Copy the Dev Containers CLI from the devtools image` and the import of
  `ghcr.io/dan-petty/devops-cli/devcontainer:buildcache`, and no step of the run shows an export of a cache

#### Scenario: A release run writes the CLI cache
- **WHEN** `uv run devops gh run view <run_id> --log` reads the log of the `Build DevContainer Image` job of a
  `publish.yml` run
- **THEN** the log shows the export of `ghcr.io/dan-petty/devops-cli/devcontainer:buildcache` and of
  `ghcr.io/dan-petty/devops-cli/devcontainer:buildcache-cli`, each with `mode=max`

### Requirement: The action gates the SBOM and the provenance on an attest input
The action SHALL take the input `attest` with the default `true`. The step
`Build the project layer and push the final image by digest` SHALL pass `--sbom=true` and
`--provenance=mode=max` when `attest` is `true`, and SHALL pass `--sbom=false` and `--provenance=false` when it is
`false`. `devcontainer-image.yml` SHALL pass `attest: "false"`, and `publish.yml` SHALL pass no `attest` value.

#### Scenario: A pull request run attests nothing
- **WHEN** `uv run devops gh run view <run_id> --log` reads the log of a `pull_request` run of `DevContainer Image`
- **THEN** the log of the step `Build the project layer and push the final image by digest` shows `--sbom=false` and
  `--provenance=false`, and the run shows no `--sbom=true` and no `--provenance=mode=max`

#### Scenario: A release run keeps the attestation
- **WHEN** `uv run devops gh run view <run_id> --log` reads the log of the `Build DevContainer Image` job of a
  `publish.yml` run
- **THEN** the log of the step `Build the project layer and push the final image by digest` shows `--sbom=true` and
  `--provenance=mode=max`, and `uv run devops gh api repos/:owner/:repo/attestations/<digest>` names
  `.github/workflows/publish.yml@refs/heads/main`

### Requirement: The pull request scan holds three permissions and skips a release pull request
The job `devcontainer-image-scan` SHALL hold `contents: read`, `packages: read` and `security-events: write` and no other permission, and SHALL run no step for a branch of this repository whose name starts with `release-please--`. The job skips with a job `if`, so GitHub can still list a run of the workflow for that branch, with the job skipped.

#### Scenario: The release pull request runs no step
- **WHEN** a person runs `uv run devops gh api 'repos/dan-petty/devops-cli/actions/workflows/image.yml/runs?per_page=100' --jq '[.workflow_runs[] | select((.head_branch | startswith("release-please--")) and .conclusion != "skipped")] | length'`
- **THEN** the command prints `0`

#### Scenario: The workflow passes its checks
- **WHEN** a person runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** both rows pass for `.github/workflows/image.yml`
