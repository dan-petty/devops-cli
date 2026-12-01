# Tasks

## 1. The release image job names

Kind: behavior.

- [x] 1.1 Write the failing tests of `devops ci job-time` with the job names of a run that calls `publish.yml`
  - Verification: `$ uv run devops ci test tests/github/test_ci_job_time.py`
- [x] 1.2 Read the names `Publish / <image> / <job>` in `src/devops_cli/ci/job_time.py`, change the help text and run `devops docs generate`
  - Verification: `$ uv run devops ci test tests/github/test_ci_job_time.py`

## 2. The workflows

Kind: other.

- [x] 2.1 Update the repository template to `v0.5.1` with the answer `release_publish_permissions`, and write `release.yml` as the render
  - Verification: `uv run devops ci --check --only actionlint,zizmor`
- [x] 2.2 Add `.github/workflows/publish.yml` with the publish jobs, and state the condition of each job of `publish.yml` and `release-image.yml` that needs another job
  - Verification: `uv run devops ci --check --only actionlint,zizmor`
- [x] 2.3 Point the attestation tests of `tests/invariants/test_workflow_contracts.py` at `publish.yml`
  - Verification: `uv run devops ci test tests/invariants/test_workflow_contracts.py`

## 3. Documents

Kind: other.

- [x] 3.1 Update `RELEASE_CYCLE.md`, `CONTRIBUTING.md`, `SECURITY.md`, `docs/SDLC.md`, `docs/TESTING.md`, the status history of ADR 0013 and the comments that name the old workflow
  - Verification: `uv run devops ci docs`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
- Pending a person: merge only when no `Release` run and no `Release Merge` run is active, auto-merge of the release pull request is off, no merged release pull request waits for its release, and no draft release waits for its publication.
- Pending a person: the first release after the merge is published and immutable with its three files and the five image tags, and the signer of its `devcontainer` image is `publish.yml`.
