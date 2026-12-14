## ADDED Requirements

### Requirement: Upload Release Assets calls the library python-dist workflow
The job `assets` (`Publish / Upload Release Assets`) of `.github/workflows/publish.yml` SHALL call `dan-petty/github-workflows/.github/workflows/python-dist.yml` pinned to a 40-character commit SHA with its release tag in a comment, grant only `contents: write`, `id-token: write`, and `attestations: write`, pass `ref`, `tag`, and `publish: true` (plus `python-version: "3.15"`), and hold no `steps` or `setup-uv` install step. `RELEASE_CYCLE.md` SHALL document the `python-dist.yml` call, attestation, and `gh attestation verify`.

#### Scenario: Workflow call passes actionlint, zizmor, and contract checks
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files`, `uv run pre-commit run zizmor --hook-stage manual --all-files`, and `uv run devops docs check` run
- **THEN** all three checks exit 0 and `assets` holds only `if`, `name`, `needs`, `permissions`, `uses`, and `with`
