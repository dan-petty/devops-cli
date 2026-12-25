# release-publication Specification

## Purpose

The order in which the `Release` run creates a release, attaches its files and publishes it, on a repository with immutable releases.

## Requirements

### Requirement: A release is published only after its files are attached
release-please SHALL create the GitHub release as a draft. The job `Upload Release Assets` SHALL attach the wheel, the sdist and `SHA256SUMS.txt` to the draft. The job `Tag the Images and Publish the Release` SHALL publish the release only after the upload passed.

#### Scenario: A release with its files
- **WHEN** the `Release` run of a release merge ends with each job passed
- **THEN** the live check `devops gh api repos/dan-petty/devops-cli/releases/latest --jq '[.draft, .immutable, (.assets | length)]'` gives `[false,true,3]`

#### Scenario: A failed upload
- **WHEN** the upload of the job fails
- **THEN** the job `Tag the Images and Publish the Release` skips, and the live check `devops gh api repos/dan-petty/devops-cli/releases --jq '.[0].draft'` gives `true`

### Requirement: The tag of a release exists before its publication
release-please SHALL create the git tag of a release at the commit of the release when it creates the draft.

#### Scenario: A draft has its tag
- **WHEN** the `Release` run of a release merge created the draft
- **THEN** the live check `devops gh api repos/dan-petty/devops-cli/git/ref/tags/<tag> --jq .object.sha` gives the commit of the release merge

### Requirement: Release pull request review guard reads GitHub REST pull request fields
The step `Request review on the release pull request` of the job `Release / Release Please`, which `.github/workflows/release.yml` calls from the library `github-workflows`, SHALL read `.user.login` and `.requested_reviewers` from `gh api "repos/$REPOSITORY/pulls/$number"` rather than from the release-please `pr` output.

#### Scenario: Release pull request already has reviewer or owner author
- **WHEN** `Request review on the release pull request` runs for an open release pull request
- **THEN** the workflow fetches `repos/$REPOSITORY/pulls/$number` and skips requesting `dan-petty` if the author or any requested reviewer matches `dan-petty`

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
Each job of `publish.yml` and of `release-image.yml` that needs another job SHALL run only when each job that it needs passed and the run is not cancelled, except the job `release` of `publish.yml`, which SHALL read no result of the image jobs. The result of the job `Release / Release Please` SHALL NOT decide it.

#### Scenario: The workflows pass their checks
- **WHEN** a maintainer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** both checks pass for `publish.yml` and `release-image.yml`

#### Scenario: The release job fails after it reports a release
- **WHEN** the job `Release / Release Please` of a run reports a release and then fails
- **THEN** the live check `devops gh api repos/:owner/:repo/actions/runs/<run>/jobs --jq '[.jobs[] | select(.name | startswith("Publish / ")) | .conclusion] | unique'` gives `["success"]` when each publish job passed

### Requirement: Each image attestation names its signer workflow
The build provenance of the `devcontainer` image SHALL name the signer `.github/workflows/publish.yml@refs/heads/main`, and the provenance of the `service`, `runner` and `mcp-server` images SHALL name `.github/workflows/release-image.yml@refs/heads/main`. `RELEASE_CYCLE.md` SHALL name both signers.

#### Scenario: The signer of a released image
- **WHEN** a person reads `devops gh api repos/:owner/:repo/attestations/<digest> --jq '.attestations[0].bundle.verificationMaterial.certificate.rawBytes'` for an image of the first release after the merge and decodes the certificate with `base64 -d | openssl x509 -inform DER -noout -ext subjectAltName`
- **THEN** the subject alternative name is the signer of that image

### Requirement: release-review-line
The release review module SHALL render one line that starts with the marker `<!-- devops-project-review -->` and holds a Markdown link to `<base>/<ISO year>-W<ISO week>/`.

#### Scenario: The module renders the line of a release
- **WHEN** `render_review_line` is called with `https://reviews.example.com` and `2026-11-16T10:00:00Z`
- **THEN** the line starts with `<!-- devops-project-review -->` and holds `[Project review for 2026-W47](https://reviews.example.com/2026-W47/)`

### Requirement: release-review-rerun
The body updater SHALL leave exactly one marked line in the body after it adds the new line.

#### Scenario: A rerun replaces the earlier marked line
- **WHEN** the line of week `2026-W47` is added to a body holding other text and a marked line of week `2026-W46`
- **THEN** the body holds one line with the marker, its URL names `2026-W47`, and the other text is unchanged

### Requirement: release-review-no-issue-number
The rendered line MUST hold no text matched by `_PULL_LINK` or `_CLOSING` in `src/devops_cli/roadmap/release_feed.py`.

#### Scenario: The feed patterns read a body with the review link
- **WHEN** the rendered line is added to a changelog holding `([#123](https://example.com/pull/123))`
- **THEN** `pull_numbers` returns `(123,)` and `closing_numbers` returns `()` before and after adding the line

### Requirement: release-review-entry-point
The module entry point SHALL read JSON with `body` and `publishedAt` from standard input and write the updated body to standard output, exiting non-zero with empty stdout when `PROJECT_REVIEW_URL` is empty.

#### Scenario: Empty base URL refuses execution
- **WHEN** `python -m devops_cli.roadmap.release_review` runs with empty `PROJECT_REVIEW_URL`
- **THEN** the command exits non-zero and writes nothing to stdout

### Requirement: release-review-job
The publish workflow SHALL include a `review-link` job that needs `release`, sets `permissions: contents: write` and `timeout-minutes: 5`, runs only when `!cancelled() && needs.release.result == 'success' && vars.PROJECT_REVIEW_URL != ''`, and passes `actionlint` and `zizmor`.

#### Scenario: Workflow linters pass
- **WHEN** `actionlint` and `zizmor` pre-commit hooks run on `.github/workflows/publish.yml`
- **THEN** both hooks exit 0 with no findings

### Requirement: release-review-doc
`RELEASE_CYCLE.md` MUST state in `When a Publish Job Fails` that a failed `review-link` job leaves the release published and a re-run runs it again.

#### Scenario: Release cycle documentation covers review-link failure
- **WHEN** a maintainer reads `When a Publish Job Fails` in `RELEASE_CYCLE.md`
- **THEN** the section names `review-link` and notes that a re-run runs it again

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

### Requirement: One job moves the image tags and then publishes the release
The job `Publish / Tag the Images and Publish the Release` SHALL read the artifact `release-image-<image>` of each image, put the release tag and `latest` on each digest that an artifact names, and then publish the release. No other job SHALL move the release tag of the service, runner or mcp-server image or publish the release.

#### Scenario: The tags and the release move together
- **WHEN** a person reads the jobs of the `Release` run of the first release after the merge with `devops gh run view <run_id> --json jobs`
- **THEN** the release `publishedAt` and the GHCR release tag of each image fall in the time of the job `Publish / Tag the Images and Publish the Release`

#### Scenario: The homelab group sees one release
- **WHEN** Renovate of dan-petty/homelab opens or updates the group pull request `devops-cli` for the first release after the merge
- **THEN** `make k8s-parity` reports no `parity.pins` failure on it

### Requirement: One tool signs the images and one tool checks them
`publish.yml` and `release-image.yml` SHALL sign the build provenance of each image with `actions/attest`. `gh attestation verify` SHALL be the check of that signature, and `RELEASE_CYCLE.md` SHALL give its full command. `devops docker` SHALL have no command that signs an image or checks a signature.

#### Scenario: The check of a released image
- **WHEN** a person runs the `gh attestation verify` command of `RELEASE_CYCLE.md` for the `devcontainer` image of the first release after the merge
- **THEN** the command exits 0

#### Scenario: The commands do not exist
- **WHEN** `devops docker sign alpine:latest` *(example)* or `devops docker verify alpine:latest` *(example)* runs
- **THEN** the command exits 2 and says that the command does not exist
