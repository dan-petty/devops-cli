# ci-image-scan Specification

## Purpose
How CI scans each container image for vulnerabilities: the composite action `.github/actions/image-scan`, or the reusable image workflow for the image builds of a pull request, runs the pinned Trivy image, records SARIF in code scanning and prints the findings in the log, and `.trivyignore.yaml` holds each image finding that no release fixes yet, scoped to one binary.

## Requirements

### Requirement: One action scans an image
`.github/actions/image-scan` SHALL run the Trivy image, pinned by tag and digest, on its `image-ref` with `--scanners vuln --severity HIGH,CRITICAL --ignore-unfixed` and its `ignore-file` (default `.trivyignore.yaml`), and write the SARIF with exit code 0. A last step SHALL run the gate with `--severity CRITICAL` and its `exit-code` (default 1). It SHALL accept `upload-sarif` (default true) and upload the SARIF under its `category` only when `upload-sarif` is true.

#### Scenario: The action is validated
- **WHEN** a developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** the command exits 0 and reports no finding in `.github/actions/image-scan/action.yml`

#### Scenario: A finding fails the scan and the log names it
- **WHEN** a job calls the action with exit code 1 on an image that holds a fixed CRITICAL finding that no entry of the ignore file matches
- **THEN** the step `Fail on a CRITICAL finding` fails, the job log shows the finding in a table, and code scanning lists an analysis of the category of the caller

#### Scenario: SARIF upload is disabled
- **WHEN** a job calls the action with `upload-sarif: "false"`
- **THEN** the scan generates the SARIF file and prints findings, but skips the upload step

### Requirement: The image jobs scan each image
The image jobs `Service Image` and `Runner Image` of `image.yml` (via the reusable workflow of `dan-petty/github-workflows`), its scan job `DevContainer Image Scan`, the `Verify` job of `release-image.yml`, the `devcontainer-smoke` job of `publish.yml`, and `devcontainer-image.yml` SHALL scan each image with Trivy and upload SARIF. The Service and MCP Server build scans SHALL use exit code 1. The Runner, DevContainer and weekly rescan scans SHALL use exit code 0.

#### Scenario: The image workflows are validated
- **WHEN** a developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** the command exits 0 and reports no finding in the image workflows

#### Scenario: Code scanning holds each image
- **WHEN** a person runs `uv run devops gh api --paginate 'repos/dan-petty/devops-cli/code-scanning/analyses?ref=refs/heads/main&tool_name=Trivy&per_page=100' --jq '.[].category' | sort -u`
- **THEN** the list holds `trivy-image-devcontainer`, `trivy-image-mcp-server`, `trivy-image-runner` and `trivy-image-service`, and no other category, because `sort -u` lists each distinct category once across all pages

#### Scenario: A finding in the runner image reports and stops no build
- **WHEN** the Runner Image job scans a runner image whose devtools tool binaries hold a fixed HIGH finding
- **THEN** the scan step exits 0, the job log shows the finding in a table, and code scanning lists the finding under `trivy-image-runner`

### Requirement: An image entry names one finding in one binary
Each entry of `vulnerabilities:` in `.trivyignore.yaml` SHALL name one finding `id`, the Trivy target of one binary in `paths`, the package that Trivy reports in `purls`, a `statement` that names the tracking issue, and an `expired_at` date. The repository SHALL hold no other ignore file for an image scan.

#### Scenario: An entry hides the finding only in its binary
- **WHEN** a developer runs `trivy image --ignorefile .trivyignore.yaml --show-suppressed --format json` on the built MCP server image, then changes the `paths` of one entry and runs it again
- **THEN** each suppressed finding names only the binary of its entry, and the second run reports the finding of the changed entry

#### Scenario: The legacy ignore files are absent
- **WHEN** a developer runs `git ls-files .trivyignore .trivyignore-mcp-server .trivyignore-tofu`
- **THEN** the command prints no path and exits 0

### Requirement: The scans of the Runner Image job run at the same time
The `Runner Image` job of `image.yml` SHALL run each image scan in parallel and SHALL wait for all of them before it ends, so a failed gate scan fails the job. The reusable image workflow SHALL give each target its own Trivy cache directory, and `.github/actions/image-scan` SHALL give each `category` its own.

#### Scenario: The scans overlap and pass
- **WHEN** a person reads the `Runner Image` job of a pull request that changes image content
- **THEN** the scans start before the earlier scans end, no log holds a cache lock error, and each category uploads its SARIF

### Requirement: Weekly rescan of each published image
The workflow `.github/workflows/image-rescan.yml` SHALL run weekly on Monday at 04:45 UTC on a matrix across each image that `publish.yml` publishes: `service`, `runner`, `mcp-server` and `devcontainer`. It SHALL scan each image from `ghcr.io` with exit code 0 and upload SARIF under category `trivy-image-<name>`.

#### Scenario: Rescan workflow lint
- **WHEN** a developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** the command exits 0 and reports no finding for `.github/workflows/image-rescan.yml`

#### Scenario: The rescan covers each published image
- **WHEN** a person reads `.github/workflows/image-rescan.yml`
- **THEN** its matrix names `service`, `runner`, `mcp-server` and `devcontainer`, matching `publish.yml`

### Requirement: A pull request uploads each Trivy image category of main
The Trivy image categories that a pull request uploads SHALL equal the four Trivy image categories that `main` holds, so the `Trivy` code scanning check of the pull request ends `success` or `failure` and its title holds no `configurations not found`. A pull request that changes none of the image inputs of `image.yml` SHALL upload no Trivy image category, so no `Trivy` check run starts for it.

#### Scenario: A pull request that changes only src ends the check with a result
- **WHEN** a person runs `uv run devops gh api 'repos/dan-petty/devops-cli/commits/<head sha>/check-runs?per_page=100' --jq '.check_runs[] | select(.name=="Trivy") | {conclusion, title: .output.title}'` for the head of a pull request that changes only files under `src/`
- **THEN** the command prints a `conclusion` of `success` or `failure`, and the `title` holds no `configurations not found`

#### Scenario: A pull request that changes only docs starts no check
- **WHEN** a person runs `uv run devops gh api 'repos/dan-petty/devops-cli/commits/<head sha>/check-runs?per_page=100' --jq '.check_runs[].name'` for the head of a pull request that changes only files under `docs/`
- **THEN** the list holds no `Trivy` check run

#### Scenario: Main holds no stale category
- **WHEN** a person runs `uv run devops gh api --paginate 'repos/dan-petty/devops-cli/code-scanning/analyses?ref=refs/heads/main&tool_name=Trivy&per_page=100' --jq '.[] | select(.category=="trivy-image-uv-seed") | .id'`
- **THEN** the command prints nothing and exits 0

### Requirement: An image scan reads no root Trivy config
`.github/actions/image-scan` SHALL pass `--config /dev/null` to each of its Trivy steps, so a key of the root `trivy.yaml` of the workspace cannot change an image scan. The root `trivy.yaml` SHALL stay the config of `trivy config`.

#### Scenario: Both Trivy steps name an empty config
- **WHEN** a developer runs `yq '[.runs.steps[] | select((.uses // "") | test("aquasecurity/trivy"))] | length' .github/actions/image-scan/action.yml`, `yq '.runs.steps[] | select((.uses // "") | test("aquasecurity/trivy")) | .with.args' .github/actions/image-scan/action.yml | grep -c -- '--config /dev/null'` and `uv run pre-commit run actionlint --hook-stage manual --all-files`
- **THEN** both `yq` commands print `2` and actionlint exits 0

#### Scenario: A root config with an invalid severity has no effect
- **WHEN** a developer runs `trivy image --config /dev/null --skip-db-update --scanners vuln alpine:3` in an empty folder whose `trivy.yaml` holds `severity: [BOGUS]`
- **THEN** Trivy shows no `invalid argument "[BOGUS]" for "--severity" flag` error and goes on to the database step

#### Scenario: The image rescan of main reads the empty config
- **WHEN** a person runs `uv run devops gh run list --workflow image-rescan.yml --branch main --status success --limit 1 --json databaseId` and `uv run devops gh run view <run_id> --log` on the first run that starts after the merge commit, which scans the 4 images of its matrix
- **THEN** the log of each step `Scan the image` holds `Loaded file_path="/dev/null"` and no step logs `Loaded file_path="trivy.yaml"`

### Requirement: A HIGH finding is reported and does not fail the gate
A fixed HIGH finding SHALL stay in the SARIF and in the table of the job log, and SHALL NOT fail a step of the action or a job of `image.yml`. The image jobs of `image.yml` SHALL pass `gate-severity: CRITICAL` to the reusable image workflow.

#### Scenario: A HIGH finding in an image of a pull request
- **WHEN** the `Service Image` job of `image.yml` scans an image that holds a fixed HIGH finding and no fixed CRITICAL finding
- **THEN** the job passes, its log shows the HIGH finding in a table, and code scanning lists the finding under `trivy-image-service`

#### Scenario: A HIGH finding with no CRITICAL finding
- **WHEN** a job calls the action with exit code 1 on an image that holds a fixed HIGH finding and no fixed CRITICAL finding
- **THEN** every step of the action passes, the job log shows the HIGH finding in a table, and the SARIF that code scanning records holds it

### Requirement: The scans of a pull request read a copy of the databases
The workflow `.github/workflows/trivy-db.yml` SHALL keep one copy of the Trivy vulnerability database and of the Java database in the Actions cache of `main`, and SHALL run two times a day. Each scan of `image.yml` SHALL restore the copies before it starts Trivy.

#### Scenario: A pull request downloads no database
- **WHEN** a person reads the logs of the jobs `Service Image`, `Runner Image` and `DevContainer Image Scan` of a pull request after a run of `Trivy Databases` on `main`
- **THEN** no log holds `Downloading artifact`, and each log names the `NextUpdate` of the database

### Requirement: An old database decides no scan
The first Trivy step of `.github/actions/image-scan` SHALL pass no `--skip-db-update`, so Trivy judges the age of a copy. A scan SHALL fail when the copy is old or missing and no registry answers. The scans of `publish.yml`, `release-image.yml`, `devcontainer-image.yml` and `image-rescan.yml` SHALL set no `database-dir`.

#### Scenario: The first step judges the copy
- **WHEN** a developer runs `yq '.runs.steps[] | select(.name == "Scan the image") | .with.args' .github/actions/image-scan/action.yml`
- **THEN** the output holds no `--skip-db-update`

#### Scenario: A release reads no copy
- **WHEN** a developer runs `grep -rl 'database-dir' .github/workflows`
- **THEN** the command prints `.github/workflows/image.yml` only
