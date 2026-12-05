## MODIFIED Requirements

### Requirement: The job Tests on Main runs the release check from the base commit
The job `Tests on Main` of `.github/workflows/ci.yml` SHALL check out the base commit of the pull request, SHALL run `python -m devops_cli.release.release_files` before the step that reads the push run of `main`, and SHALL fail when that command exits 1. The changed workflow SHALL pass `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`.

#### Scenario: The changed workflow passes the validator
- **WHEN** The developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` on the changed `.github/workflows/ci.yml`.
- **THEN** The command exits 0 and reports no finding.
