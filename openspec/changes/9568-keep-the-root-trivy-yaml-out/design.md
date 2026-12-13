# Design

## Context

See `proposal.md` - Why.

- `.github/actions/image-scan/action.yml` holds two `docker://` steps of the pinned Trivy 0.77.0
  image: `Scan the image` (`:53-60`) and `Print the findings` (`:65-74`). Both run `trivy image`.
- The runner starts each container with the workspace as its working directory
  (`.github/actions/image-scan/action.yml:50-51`), and the caller has checked the repository out
  there. So `trivy.yaml` in the working directory of the container is the root file of the
  repository.
- Trivy reads `trivy.yaml` from its working directory unless `--config` names a file
  (`src/devops_cli/security/trivy.py:160`), and `--config` with an empty file stops that read
  (`src/devops_cli/security/trivy.py:162` with `CONST_REVIEW_SCAN_TRIVY_CONFIG = "{}\n"`,
  `src/devops_cli/config/constants.py:717`; #972).
- 8 steps call the action (`ci.yml:604`, `:728`, `:745`, `devcontainer-image.yml:90`,
  `image-rescan.yml:51`, `image-scan-pr.yml:65`, `publish.yml:272`, `release-image.yml:193`), so a
  change of the action reaches each image scan and no workflow file changes.
- The root `trivy.yaml` of `main` holds `rego.data: [.trivy/data]` and a comment that says each
  Trivy run from the root reads the file.

## Goals / Non-Goals

**Goals:**

- An image scan reads no root `trivy.yaml`, in each of the 8 callers, in both Trivy steps.
- The root `trivy.yaml` stays the config of `trivy config`, and its comment says which runs read it.
- Every other flag of the two steps, and `.trivyignore.yaml`, keep their effect.

**Non-Goals:**

- Moving, renaming or splitting `trivy.yaml`, or moving the KSV-0125 data out of `.trivy/data`.
- Adding `trivy.yaml` or `.trivy` to `IMAGE_CONTENT_PATHS` or to `on.pull_request.paths`, or
  changing the hook `image-scan-paths`.
- A guard that fails when `trivy.yaml` gains a key that an image scan would use. The explicit
  config makes such a key harmless, so a guard over the keys of the file has nothing to protect.
- The Trivy steps of the reusable workflow of #7330. It moves the image checks; its steps take the
  same flag when it lands, and the workflow follow-up of `tasks.md` names it.
- The scans of `devops scan report`, of the `Security Scan` step of `ci.yml` and of `trivy config .`
  by hand. They read the root `trivy.yaml` on purpose.

## Decisions

### D1: Both Trivy steps pass `--config /dev/null`

`--config /dev/null` is the first flag of each `args` block, after `image`. It gives Trivy an empty
config that the container already holds, so no file joins the repository and no caller changes.

Proof with Trivy 0.77.0 (`trivy --version`) in an empty folder:

- `trivy image --skip-db-update --scanners vuln alpine:3` with a `trivy.yaml` that holds
  `severity: [BOGUS]` prints `Loaded file_path="trivy.yaml"` and `Fatal error flag error: unable to
  parse flags: unable to parse flag: invalid argument "[BOGUS]" for "--severity" flag`.
- The same command with `--config /dev/null` prints `Loaded file_path="/dev/null"` and stops at
  `--skip-db-update cannot be specified on the first run`, with no flag error.
- With `db.repository` set to `oci://bogus.example.com/db` in the root `trivy.yaml`, the args of the
  step `Scan the image` log `repository="oci://bogus.example.com/db:2"` and download that
  repository. The same args with `--config /dev/null` log
  `repo="mirror.gcr.io/aquasec/trivy-db:2"`. A key that the action does not name therefore reaches
  the scan today, and the empty config stops it.
- The step `Print the findings` holds `--quiet`, so it logs no `Loaded` line today and after the
  change: the flag changes the config of that step without a line in its log.

Rejected: an input of the action, such as `trivy-config` with default `/dev/null`. The 8 callers
(`grep -rn "uses: ./\.github/actions/image-scan" .github/workflows/*.yml` prints 8 lines) need no
other value, so the input is configuration that no caller sets.

Rejected: a committed empty config, such as `.trivy/image-scan.yaml`, named by both steps. It adds a
file that a person must keep empty, and the flag `--config /dev/null` gives the same empty config
with no file, as the `Loaded file_path="/dev/null"` line above shows.

### D2: The image path lists stay unchanged

Rejected: add `trivy.yaml` and `.trivy` to `IMAGE_CONTENT_PATHS` (`.github/workflows/ci.yml:539`,
`:638`) and to `on.pull_request.paths` (`.github/workflows/image-scan-pr.yml:10`). The evidence:

- Three callers of the action run with no pull request and would still read the root file:
  `image-rescan.yml:51` (weekly), `publish.yml:272` and `release-image.yml:193`.
- Each change of the KSV data, which is one file today (`.trivy/data/ksv0125.yaml`), would build and
  scan the Service, MCP Server and Runner images (`ci.yml:604`, `:728`, `:745`) and the devcontainer
  image (`image-scan-pr.yml:65`), with no effect on any scan.

### D3: The two comments state the reason

- The comment above the step `Scan the image` (`action.yml:47-52`) gains the reason: the working
  directory holds the root `trivy.yaml`, which is the config of `trivy config`, so both steps name an
  empty config.
- The comment at the top of `trivy.yaml` (`trivy.yaml:1-5`) says that an image scan does not read the
  file and names the empty config of the action. Its first sentence today, that each Trivy run from
  the root reads the file, becomes false with D1, so the sentence narrows to the `trivy config`
  runs.

Rejected: leave both comments as they are. `trivy.yaml:2-3` would then tell a reader that each
Trivy run from the root reads the file, which D1 makes false, and a later person would add the path
to the image lists, which D2 rejects.

### D4: The change carries the delta of `ci-image-scan`

`openspec/specs/ci-image-scan` owns the action and the scans of the image workflows, and #7654
carried its delta the same way. The delta adds one requirement, `An image scan reads no root Trivy
config`, and modifies none: the flags that `One action scans an image` names keep their effect, and
its description would take 507 characters, 7 past the 500-character limit, if the new flag joined
it.

The change also carries a MODIFIED delta of `trivy-config-alerts`. Its requirement `The config scan
reads the check data of the repository` says that each Trivy run from the root reads the check data.
An image scan reads no root `trivy.yaml` after D1, so the delta narrows the sentence to each
`trivy config` run from the root, as D3 does for the comment of `trivy.yaml`. The delta holds the
whole live requirement and its 2 scenarios.

## Risks / Trade-offs

- **A third Trivy step joins the action with no flag** → the check of the spec counts the Trivy steps
  and the steps that carry the flag, and both counts must match, so a new step without the flag fails
  the check of the implementing pull request.
- **The container of the step reads another `/dev/null`** → `/dev/null` is a device file of each
  Linux container, and no Docker engine reaches this plan run (`docker` is not on `PATH`). The
  post-merge check reads the log of the image rescan of `main` for `Loaded file_path="/dev/null"`, so a container
  that reads another file fails that check.
- **A later image scan needs a repository-wide setting of `trivy.yaml`** → the setting goes into the
  `args` of the action, where a reader of the action sees it, and not into a file that belongs to
  `trivy config`. The image scans of the repository share one action, so the flag serves each caller.
- **A reader looks for the config of the image scan in `trivy.yaml`** → the comment of the action and
  the comment of the file name the empty config, and the step `Scan the image` logs
  `Loaded file_path="/dev/null"` in each scan.

## Migration Plan

The change lands with its merge and holds no state to migrate. A revert of the commit restores the
read of the root file, and no data or workflow run needs a step.

## Open Questions

None.
