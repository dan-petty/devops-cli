# Tasks

## 1. Both Trivy steps name an empty config

Kind: workflows. Reads: `.github/actions/image-scan/action.yml`, `.github/workflows/ci.yml`, `.github/workflows/image-scan-pr.yml`, `.pre-commit-config.yaml`. Changes: `.github/actions/image-scan/action.yml`.

- [x] 1.1 Add `--config /dev/null` to the `args` of the step `Scan the image` of `.github/actions/image-scan/action.yml`, as the first flag after `image`, before `--cache-dir`. Keep each other flag of the step.
  - Verification: `$ yq '.runs.steps[] | select(.name == "Scan the image") | .with.args' .github/actions/image-scan/action.yml | grep -c -- '--config /dev/null'` prints `1`
- [x] 1.2 Add `--config /dev/null` to the `args` of the step `Print the findings` of the same file, as the first flag after `image`, before `--cache-dir`. Keep each other flag of the step, including `--quiet`.
  - Verification: `$ yq '[.runs.steps[] | select((.uses // "") | test("aquasecurity/trivy"))] | length' .github/actions/image-scan/action.yml` prints `2`, and `$ yq '.runs.steps[] | select((.uses // "") | test("aquasecurity/trivy")) | .with.args' .github/actions/image-scan/action.yml | grep -c -- '--config /dev/null'` prints `2`
- [x] 1.3 Extend the comment above the step `Scan the image` (`.github/actions/image-scan/action.yml:47-52`) with the reason: the working directory of the runner holds the root `trivy.yaml`, which is the config of `trivy config`, so both steps name an empty config and a key of that file cannot change an image scan. Name the empty config in the text, and keep the sentences on the cache directory, the Docker socket and the Renovate pin.
  - Verification: `$ grep -n -i 'empty config' .github/actions/image-scan/action.yml` prints the line of the comment that names the root `trivy.yaml`, and `$ uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` exits 0
- [x] 1.4 Confirm that the image path lists keep their entries and that the hook `image-scan-paths` agrees with them. Change neither list, and change no workflow file.
  - Verification: `$ uv run pre-commit run image-scan-paths --hook-stage manual --all-files` exits 0, and `$ git diff --stat origin/main -- .github/workflows/ci.yml .github/workflows/image-scan-pr.yml` prints nothing

## 2. The root config comment names the image scans

Kind: config. Reads: `trivy.yaml`, `.github/actions/image-scan/action.yml`, `SECURITY.md`, `openspec/specs/trivy-config-alerts/spec.md`. Changes: `trivy.yaml`, and the delta of `trivy-config-alerts` in this change.

- [x] 2.1 Rewrite the comment at the top of `trivy.yaml`. Say that an image scan does not read the file and that both Trivy steps of `.github/actions/image-scan` pass `--config /dev/null`. Narrow the sentence that says each Trivy run from the root reads the file to the `trivy config` runs: `devops scan report`, the `Security Scan` step of CI and `trivy config .` by hand. Keep the sentence about the empty config of a review (#972) and the `rego.data` comment. Change no key of the file.
  - Verification: `$ grep -n -i 'image scan' trivy.yaml` prints a line that says an image scan does not read the file, and `$ uv run pre-commit run --hook-stage manual --files trivy.yaml` exits 0

- [x] 2.2 Keep the delta `specs/trivy-config-alerts/spec.md` in step with the narrowed comment of `trivy.yaml`. It holds a MODIFIED requirement "The config scan reads the check data of the repository" with the whole live text and both scenarios, and it says "each `trivy config` run from the root" in place of "each Trivy run from the root". Change no other word of the requirement.
  - Verification: `$ git grep -n -i 'each Trivy run' -- openspec/specs trivy.yaml` prints nothing after the archive of the change, and `$ openspec validate 9568-keep-the-root-trivy-yaml-out --strict` exits 0

## 3. The checks of the repository pass

Kind: integration checks. Reads: the files of groups 1 and 2. Changes: none.

- [x] 3.1 Run the args of the step `Scan the image` with the Trivy 0.77.0 binary in an empty folder whose `trivy.yaml` holds `severity: [BOGUS]`, and confirm that Trivy reads `/dev/null` and shows no `--severity` flag error.
  - Verification: `$ cd "$(mktemp -d)" && printf 'severity: [BOGUS]\n' > trivy.yaml && trivy image --config /dev/null --skip-db-update --scanners vuln alpine:3` prints `Loaded file_path="/dev/null"` and stops at the database step, with no `invalid argument "[BOGUS]" for "--severity" flag`
- [x] 3.2 Run the gate of the repository over the tree and fix each finding.
  - Verification: `$ make lint` exits 0
- [x] 3.3 Validate the change.
  - Verification: `$ openspec validate 9568-keep-the-root-trivy-yaml-out --strict` exits 0 and prints no INFO line
- [x] 3.4 Read the log of the `DevContainer Image Scan` job of the pull request, which runs `.github/actions/image-scan` from the head, and confirm that the step `Scan the image` reads the empty config.
  - Verification: `$ uv run devops gh run view <run_id> --log | grep -c 'file_path="/dev/null"'` prints at least `1` for the run of the head, and `$ uv run devops gh run view <run_id> --log | grep -c 'file_path="trivy.yaml"'` prints `0`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with `uv run devops openspec archive 9568-keep-the-root-trivy-yaml-out`.
- Pending an agent: after the merge, wait for the first run of `image-rescan.yml` on `main` that starts after the merge commit. The run of the weekly schedule is enough. A push to `main` runs no image scan, because the image jobs of `ci.yml` run only for a pull request or a manual run. Get its id with `uv run devops gh run list --workflow image-rescan.yml --branch main --status success --limit 1 --json databaseId,createdAt`, then run `uv run devops gh run view <run_id> --log | grep -c 'file_path="/dev/null"'` and `uv run devops gh run view <run_id> --log | grep -c 'file_path="trivy.yaml"'`. Post both counts in one comment on #9568: the first must be 4, one for each image of the matrix, and the second must be 0. Stop and return the item when a count differs or the run fails.
- Pending an agent: when #7330 lands, give `--config /dev/null` to each Trivy step of the reusable workflow that it adds, and post in one comment on #7330 the count of `yq '.jobs[].steps[] | select((.uses // "") | test("aquasecurity/trivy")) | .with.args' <workflow path> | grep -c -- '--config /dev/null'` beside the count of the Trivy steps of that workflow, which must be equal.
