## ADDED Requirements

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
