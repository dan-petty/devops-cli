## MODIFIED Requirements

### Requirement: A release is published only after its files are attached
release-please SHALL create the GitHub release as a draft. The job `Upload Release Assets` SHALL attach the wheel, the sdist and `SHA256SUMS.txt` to the draft. The job `Tag the Images and Publish the Release` SHALL publish the release only after the upload passed.

#### Scenario: A release with its files
- **WHEN** the `Release` run of a release merge ends with each job passed
- **THEN** the live check `devops gh api repos/dan-petty/devops-cli/releases/latest --jq '[.draft, .immutable, (.assets | length)]'` gives `[false,true,3]`

#### Scenario: A failed upload
- **WHEN** the upload of the job fails
- **THEN** the job `Tag the Images and Publish the Release` skips, and the live check `devops gh api repos/dan-petty/devops-cli/releases --jq '.[0].draft'` gives `true`

### Requirement: A publish job reads only the jobs that it needs
Each job of `publish.yml` and of `release-image.yml` that needs another job SHALL run only when each job that it needs passed and the run is not cancelled, except the job `release` of `publish.yml`, which SHALL read no result of the image jobs. The result of the job `Release / Release Please` SHALL NOT decide it.

#### Scenario: The workflows pass their checks
- **WHEN** a maintainer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** both checks pass for `publish.yml` and `release-image.yml`

#### Scenario: The release job fails after it reports a release
- **WHEN** the job `Release / Release Please` of a run reports a release and then fails
- **THEN** the live check `devops gh api repos/:owner/:repo/actions/runs/<run>/jobs --jq '[.jobs[] | select(.name | startswith("Publish / ")) | .conclusion] | unique'` gives `["success"]` when each publish job passed

### Requirement: release-review-job
The publish workflow SHALL include a `review-link` job that needs `release`, sets `permissions: contents: write` and `timeout-minutes: 5`, runs only when `!cancelled() && needs.release.result == 'success' && vars.PROJECT_REVIEW_URL != ''`, and passes `actionlint` and `zizmor`.

#### Scenario: Workflow linters pass
- **WHEN** `actionlint` and `zizmor` pre-commit hooks run on `.github/workflows/publish.yml`
- **THEN** both hooks exit 0 with no findings

### Requirement: Upload Release Assets calls the library python-dist workflow
The job `assets` (`Publish / Upload Release Assets`) of `.github/workflows/publish.yml` SHALL call `dan-petty/github-workflows/.github/workflows/python-dist.yml` pinned by 40-char commit SHA with release tag comment, grant only `contents`, `id-token`, and `attestations` write scopes, pass `ref`, `tag`, `publish: false`, and `python-version`, and hold no `steps`. `RELEASE_CYCLE.md` SHALL name `python-dist.yml`, attestation, and `gh attestation verify`.

#### Scenario: Workflow call passes actionlint, zizmor, and contract checks
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files`, `uv run pre-commit run zizmor --hook-stage manual --all-files`, and `uv run devops docs check` run
- **THEN** all three checks exit 0 and `assets` holds only `if`, `name`, `needs`, `permissions`, `uses`, and `with`

### Requirement: The publication waits for no image job
The job `Publish / Upload Release Assets` SHALL need only the job `Publish / Guard the Published Version`. The job `Publish / Tag the Images and Publish the Release` SHALL wait for the image jobs and read no result of them. A failed image job SHALL NOT leave the release a draft.

#### Scenario: A failed image job
- **WHEN** an image job of the `Release` run of a release merge fails and the upload passes
- **THEN** the live check `devops gh api repos/dan-petty/devops-cli/releases/tags/<tag> --jq .draft` gives `false`

#### Scenario: The job graph
- **WHEN** a maintainer runs `uv run pytest tests/invariants/test_workflow_contracts.py`
- **THEN** the tests pass

## ADDED Requirements

### Requirement: One job moves the image tags and then publishes the release
The job `Publish / Tag the Images and Publish the Release` SHALL read the artifact `release-image-<image>` of each image, put the release tag and `latest` on each digest that an artifact names, and then publish the release. No other job SHALL move the release tag of the service, runner or mcp-server image or publish the release.

#### Scenario: The tags and the release move together
- **WHEN** a person reads the jobs of the `Release` run of the first release after the merge with `devops gh run view <run_id> --json jobs`
- **THEN** the release `publishedAt` and the GHCR release tag of each image fall in the time of the job `Publish / Tag the Images and Publish the Release`

#### Scenario: The homelab group sees one release
- **WHEN** Renovate of dan-petty/homelab opens or updates the group pull request `devops-cli` for the first release after the merge
- **THEN** `make k8s-parity` reports no `parity.pins` failure on it
