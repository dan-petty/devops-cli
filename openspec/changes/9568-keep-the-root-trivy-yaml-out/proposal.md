# Proposal: #9568

## Why

The root `trivy.yaml` is the config of `trivy config` (#9566). Trivy reads `trivy.yaml` from its
working directory when no `--config` flag names a file (`src/devops_cli/security/trivy.py:160`),
and the runner starts the Trivy image of `.github/actions/image-scan` with the workspace as its
working directory (`.github/actions/image-scan/action.yml:50-51`). So each of the 8 image scans
reads the root `trivy.yaml` too. The file holds only `rego.data` today, and the image scans run
`--scanners vuln`, so the file has no effect on them now. A later key, such as `severity`,
`scanners` or `ignore-unfixed`, would change every image scan. The pull request that adds such a
key changes no path of `IMAGE_CONTENT_PATHS` (`.github/workflows/ci.yml:539`, `:638`) and no path of
`on.pull_request.paths` (`.github/workflows/image-scan-pr.yml:10`), so it runs no image scan: the
change would show only after the merge, in the weekly rescan or a release (#9568).

## What Changes

- Pass `--config /dev/null` to both Trivy steps of `.github/actions/image-scan/action.yml`, the step
  `Scan the image` (`:53-60`) and the step `Print the findings` (`:65-74`). An image scan then reads
  only the flags that the action names.
- State in the comment above the step `Scan the image` why both steps name an empty config: the
  working directory of the runner holds the root `trivy.yaml`, which is the config of
  `trivy config`.
- Rewrite the comment at the top of `trivy.yaml`, so it says that an image scan does not read the
  file, and names the empty config that both steps pass.
- Leave `IMAGE_CONTENT_PATHS` (`.github/workflows/ci.yml:539`, `:638`) and
  `on.pull_request.paths` (`.github/workflows/image-scan-pr.yml:10`) as they are. The hook
  `image-scan-paths` (`.pre-commit-config.yaml:379-395`) keeps the two lists equal, and a change of
  the KSV data still runs no image scan, because that change has no effect on one.
- Add the delta of `ci-image-scan`. The workflows are observable behavior in this repository, as in
  #7654: the capability owns the flags of the action and the scans of the image workflows.

## Capabilities

### New Capabilities

- None.

### Modified Capabilities

- `ci-image-scan`: a requirement is added that both Trivy steps of the action pass an empty config,
  so an image scan reads no root `trivy.yaml`.
- `trivy-config-alerts`: the requirement "The config scan reads the check data of the repository"
  narrows "each Trivy run from the root" to "each `trivy config` run from the root", because an
  image scan no longer reads the root `trivy.yaml`.

## Impact

- The step `Scan the image` logs `INFO Loaded file_path="/dev/null"`. The step `Print the findings`
  holds `--quiet`, so it logs no `Loaded` line.
- Every other flag of the two steps stays: `--cache-dir`, `--scanners vuln --severity
  HIGH,CRITICAL --ignore-unfixed`, `--timeout`, `--ignorefile`, `--exit-code`, `--format` and
  `--table-mode`. `.trivyignore.yaml` still applies, because `--ignorefile` names it.
- `devops scan report`, the `Security Scan` step of CI and `trivy config .` from the root keep
  reading the root `trivy.yaml`, so the KSV-0125 data still reaches them (SECURITY.md, "Check
  data").
- No path under `src/` changes: no test, no coverage floor, no command documentation and no
  `tuicr` review.
- No new dependency and no new file: the change uses the flag `--config` of the Trivy 0.77.0 image
  that the action already pins, and `/dev/null` is a device file of every Linux container.

This change fits one pull request.

## Feasibility

The premise holds against the repository of 2026-12-13, with Trivy 0.77.0 (`trivy --version`):

- `trivy --version` from the root prints `INFO Loaded file_path="trivy.yaml"`, so Trivy reads the
  `trivy.yaml` of its working directory.
- In an empty folder whose `trivy.yaml` holds `severity: [BOGUS]`, `trivy image --skip-db-update
  --scanners vuln alpine:3` prints `Loaded file_path="trivy.yaml"` and `Fatal error flag error:
  unable to parse flags: unable to parse flag: invalid argument "[BOGUS]" for "--severity" flag`.
  The same command with `--config /dev/null` prints `Loaded file_path="/dev/null"`, starts the
  vulnerability database step and shows no flag error.
- The args of the step `Scan the image`, with `--config /dev/null` and a root `trivy.yaml` that
  holds `severity: [BOGUS]`, print `Loaded file_path="/dev/null"` and go on to `Downloading
  vulnerability DB`. The args of the step `Print the findings` print no `Loaded` line, because they
  hold `--quiet`.
- A key that the action does not name reaches the scan. With `db.repository` set to
  `oci://bogus.example.com/db` in the root `trivy.yaml`, the args of the step `Scan the image` log
  `Adding schema version to the DB repository ... repository="oci://bogus.example.com/db:2"` and
  download that repository. The same args with `--config /dev/null` download
  `mirror.gcr.io/aquasec/trivy-db:2`.
- `grep -rn "uses: ./\.github/actions/image-scan" .github/workflows/*.yml` names 8 steps:
  `ci.yml:604`, `:728` and `:745`, `devcontainer-image.yml:90`, `image-rescan.yml:51`,
  `image-scan-pr.yml:65`, `publish.yml:272` and `release-image.yml:193`. Each one runs the action,
  so the new flag reaches each image scan.
- #9566 is on `main`: `git ls-tree origin/main --name-only trivy.yaml .trivy` prints both paths, and
  its change folder is archived at
  `openspec/changes/archive/2026-12-12-9566-trust-ghcr-io-for-ksv-0125`. The acceptance criterion of
  the issue that updates the comment of `trivy.yaml` therefore applies.
- `yq '[.runs.steps[] | select((.uses // "") | test("aquasecurity/trivy"))] | length'
  .github/actions/image-scan/action.yml` prints `2`, the number of Trivy steps that must carry the
  flag.
- `.gitleaks.toml:50-56` allowlists `/dev/null` in the rule `device-path`. `gitleaks dir` with
  `.gitleaks.toml` over a YAML file that holds `--config /dev/null` reports `no leaks found`, so the
  hook `gitleaks` of a commit passes with the flag.

One proof cannot run in this plan run: no Docker engine reaches it (`docker` is not on `PATH`), so
no container of the action runs here. The log of the `DevContainer Image Scan` job of the pull
request proves the flag in the container (task 3.4 of `tasks.md`), and the post-merge check reads
the same line in the image rescan of `main` (`image-rescan.yml`).

## Existing Tool Considered

Trivy, the scanner that the repository already uses, covers the need with the flag `--config`. The
alternatives check of 2026-12-12 in the issue body records the verdict `in-use` for
https://github.com/aquasecurity/trivy (Apache-2.0, last activity 2026-12-11, maintained). The change
sets a flag of the pinned image and builds no code. Build cost: none. The internal code it deletes
is none.
