## MODIFIED Requirements

### Requirement: A release is published only after its images are tagged
The job `Publish / Upload Release Assets` SHALL start only after each job of the `Release` run that pushes or tags an image passed: the three `DevContainer Image` jobs of `publish.yml`, and the `Build`, `Verify` and `Attest & Tag` jobs of each image of `release-image.yml`. A failed or skipped image job SHALL leave the release a draft. After a passed release job, "Re-run failed jobs" SHALL publish the release when the failed jobs pass.

#### Scenario: The images are tagged before the publication
- **WHEN** the `Release` run of a release merge ends with each job passed
- **THEN** the live check `devops gh api repos/dan-petty/devops-cli/actions/runs/<run>/jobs --jq '[.jobs[] | select(.name | test("Attest & Tag")) | .completed_at] | max'` gives a time earlier than the live check `devops gh api repos/dan-petty/devops-cli/releases/tags/<tag> --jq .published_at`

#### Scenario: A failed image job keeps the draft
- **WHEN** an image job of the `Release` run of a release merge fails
- **THEN** the job `Publish / Upload Release Assets` is skipped, and the live check `devops gh api repos/dan-petty/devops-cli/releases/tags/<tag> --jq .draft` gives `true`

#### Scenario: A re-run publishes the draft
- **WHEN** a person clicks **Re-run failed jobs** on that run and the failed jobs pass
- **THEN** the job `Publish / Upload Release Assets` runs, and the live check `devops gh api repos/dan-petty/devops-cli/releases/tags/<tag> --jq .draft` gives `false`

#### Scenario: The job graph
- **WHEN** a maintainer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` on `.github/workflows/publish.yml`
- **THEN** both checks pass, and the `needs` of the job `assets` hold each job of `publish.yml` with the permission `packages: write`

### Requirement: The release run calls the publish workflow for a release
`.github/workflows/release.yml` SHALL be the render of the repository template with the answer `release_publish_permissions`. Its job `Publish` SHALL call `.github/workflows/publish.yml` with the release tag and the release commit, and with no secret, only in a run that reports a release, also when the job `Release / Release Please` then fails. Each job of `publish.yml` and of `release-image.yml` that reads the repository SHALL check out the release commit.

#### Scenario: A run with no release
- **WHEN** a push to `main` creates no release
- **THEN** the live check `devops gh api repos/:owner/:repo/actions/runs/<run>/jobs --jq '[.jobs[] | [.name, .conclusion]]'` gives `Release / Release Please` as `success` and one job `Publish` as `skipped`

#### Scenario: The call and its permissions
- **WHEN** a maintainer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** both checks pass, so the call grants each permission of the jobs that it calls and gives each required input of `publish.yml`

#### Scenario: GitHub accepts the permissions
- **WHEN** the first push to `main` after the merge starts the `Release` run
- **THEN** the live check `devops gh api repos/:owner/:repo/actions/runs/<run> --jq .conclusion` does not give `startup_failure`

### Requirement: A publish job reads only the jobs that it needs
Each job of `publish.yml` and of `release-image.yml` that needs another job SHALL run only when each job that it needs passed and the run is not cancelled. The result of the job `Release / Release Please` SHALL NOT decide it.

#### Scenario: The workflows pass their checks
- **WHEN** a maintainer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** both checks pass for `publish.yml` and `release-image.yml`

#### Scenario: The release job fails after it reports a release
- **WHEN** the job `Release / Release Please` of a run reports a release and then fails
- **THEN** the live check `devops gh api repos/:owner/:repo/actions/runs/<run>/jobs --jq '[.jobs[] | select(.name | startswith("Publish / ")) | .conclusion] | unique'` gives `["success"]` when each publish job passed
