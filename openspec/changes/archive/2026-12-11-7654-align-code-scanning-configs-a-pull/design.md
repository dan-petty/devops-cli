# Design

## Context

See proposal.md - Why for the motivation. The state that shapes the approach:

- The configurations of `main` come from the release (`.github/workflows/publish.yml:272-275`, `:389-390`) and the
  weekly rescan (`.github/workflows/image-rescan.yml:34`, `:49-55`): `trivy-image-service`, `trivy-image-runner`,
  `trivy-image-mcp-server` and `trivy-image-devcontainer`, plus the stale `trivy-image-uv-seed` of the image that #8775
  deleted.
- `.github/workflows/ci.yml:486-505` and `:566-576` scan an image only when the pull request changes one of the 14
  paths of `IMAGE_CONTENT_PATHS` (`.github/workflows/ci.yml:491-505`, `:590-604`). A pull request that changes an image
  input uploads `trivy-image-service`, `trivy-image-mcp-server` and `trivy-image-runner`; a pull request that changes no
  image input uploads no Trivy category.
- `.github/workflows/devcontainer-image.yml:6-7` holds `on: workflow_dispatch:` only, after #9137 (commit
  `2156609e8`) removed the `pull_request` and `schedule` triggers. Its `scan-upload` job
  (`.github/workflows/devcontainer-image.yml:104-123`) still uploads `trivy-image-devcontainer`, but no pull request
  reaches it.
- Code scanning compares the configurations of the head with the configurations of `main`. The issue's two data points
  give the arithmetic: 4 uploaded of 5 gave `1 configuration not found` (#8341, head `c35c8eb`), and 3 of 5 gave `2`
  (#8829, head `058985d`).
- `docs/SDLC.md:225` fixes the form of a check that is not required and applies to some paths: "give it a workflow of
  its own with the native `on.pull_request.paths` filter ... A filter in a step, such as `dorny/paths-filter` or
  `git diff`, starts a runner on each push and waits in the queue for it." `docs/SDLC.md:228` requires the skip of the
  release pull request: "A new job that no rule of `main` reads gets the same condition."

## Goals / Non-Goals

**Goals:**

- A pull request that uploads a Trivy category uploads all four categories of `main`, so the `Trivy` check ends
  `success` or `failure`.
- `main` holds no configuration of an image that no workflow uploads.
- The living specs state the trigger of the DevContainer Image workflow and the category set of a pull request.

**Non-Goals:**

- No build of the devcontainer image on a pull request. That job averages more than 360 s (#8090).
- No shared SARIF category for the Trivy image scans.
- No stop of the devcontainer upload on `main`. It lowers the coverage.
- No change under `src/`, so no test, no coverage floor and no command documentation.

## Decisions

### The pull request scan is a workflow of its own, scoped to the image inputs

`.github/workflows/image-scan-pr.yml` runs on `pull_request` to `main` with `on.pull_request.paths` naming the same
paths as `IMAGE_CONTENT_PATHS` of `ci.yml`, and on `workflow_dispatch`. Its job `devcontainer-image-scan`, named
`DevContainer Image Scan`, holds `timeout-minutes: 5`, checks out the repository, holds `contents: read`,
`packages: read` and `security-events: write`, logs in to `ghcr.io`, and scans
`ghcr.io/<repository>/devcontainer:latest` with `.github/actions/image-scan` under the category
`trivy-image-devcontainer`, the exit code `0` and `timeout-minutes: 4` on the step. A pull request therefore uploads
either all four Trivy categories of `main` or none of them, so after the deletion below no pull request ends the check
`neutral`.

The job also holds the skip of the release pull request: `!(startsWith(github.head_ref, 'release-please--') &&
github.event.pull_request.head.repo.full_name == github.repository)`. The release pull request changes
`pyproject.toml` and `uv.lock`, which are image inputs, and `ci.yml` skips its image jobs for it
(`.github/workflows/ci.yml:469-472`), so without the skip it would upload one of four categories.

The cost is a second copy of the 14 paths, because an `on.pull_request.paths` filter cannot read the `env` of `ci.yml`.
A comment above `paths` names `.github/workflows/ci.yml` as the owner of the list and names the hook that guards it. The
lasting guard is the pre-commit hook `image-scan-paths` (stages `pre-push` and `manual`, on a change of `ci.yml` or of the
new workflow). Its entry is `yq` (mikefarah, MIT, in the devcontainer and on the GitHub-hosted runner) and `diff`: it
compares the sorted `IMAGE_CONTENT_PATHS` of `ci.yml` with the sorted `on.pull_request.paths` of the new workflow with
`/**` cut. It builds no code, and it is a validator of a workflow, so it breaks no rule of docs/TESTING.md that forbids a
test of a workflow. No existing hook or test compares the two files: `tests/invariants/test_workflow_contracts.py` checks
limits, pins and skips, not path lists, and a new test that reads a workflow is refused (docs/TESTING.md). A drift also
shows as a `Trivy` check that ends `neutral`, which the post-merge check reads.

### A pull request that changes only `.devcontainer/` gets no scan

Such a pull request changes no path of `IMAGE_CONTENT_PATHS`, so `ci.yml` uploads no Trivy category for it. An upload of
`trivy-image-devcontainer` alone would end the check `neutral` with `3 configurations not found`, which is the defect
this item removes. The new workflow therefore holds no `.devcontainer` path, and the third acceptance criterion of
#7654 holds for a pull request that changes a devcontainer input that is also an image input (`pyproject.toml`,
`uv.lock`, `README.md`, `.dockerignore`, `.github/actions/image-scan`). The decision and its evidence are in
proposal.md (Feasibility) and in a comment on #7654. Pull requests #9229, #9190, #9187 and #9206 of 2026-12-09 show the
arithmetic: 3 of 5 categories gave `2 configurations not found`. The devcontainer image keeps its release scan
(`.github/workflows/publish.yml:272-275`) and its weekly scan (`.github/workflows/image-rescan.yml:34`).

### The workflow also runs on a manual dispatch, and its proof runs on `main`

The workflow holds `workflow_dispatch`, so a person can repeat the scan of the published image. GitHub starts a
`workflow_dispatch` run only for a workflow file that exists on the default branch
(https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows), so a dispatch of the
file on the branch of this pull request fails, and no pull request of this change changes an image input, so its
`pull_request` run never starts. The proof of the upload therefore runs after the merge: an agent dispatches the
workflow on `main` and reads the new analysis of `trivy-image-devcontainer` on `refs/heads/main`. A manual run on `main`
uploads the category that `main` already holds, so it adds no configuration. The first pull request that changes an
image input then proves the end state.

### The stale analyses go in this pull request, and need no proof of the workflow

An agent deletes each analysis of the category `trivy-image-uv-seed` on `refs/heads/main` with
`DELETE /repos/dan-petty/devops-cli/code-scanning/analyses/<id>`, from the newest analysis, and follows each
`confirm_delete_url` of the reply until it is null. SECURITY.md ("Agent Steps", "Cleanup after a migration") lets an
agent remove one object at a time with the command that made it. The deletion depends only on the census of the
categories. It lowers no coverage:
`grep -rn uv-seed .github/` exits 1, so no workflow uploads the category again, and its image left the repository in
#8775.

### The design goes to two living specs

`openspec/specs/ci-devcontainer-image/spec.md` owns the trigger of `.github/workflows/devcontainer-image.yml` and the
scan of the devcontainer image. Its delta renames and modifies the trigger requirement to the manual dispatch that the
`on:` block holds, and adds the requirement of the pull request scan. `openspec/specs/ci-image-scan/spec.md` owns the
action, the exit code of each job and the categories. Its delta names the new workflow in `The image jobs scan with the
action` and adds the requirement of the category set of a pull request. CONTEXT.md states that only `openspec archive`
writes a living spec, from the deltas of the change (ADR 0062).

### The CI document gains the section of the workflow

`docs/SDLC.md:262` describes the DevContainer Image under Phase 4, beside `image-rescan.yml`. A new section,
`The Pull Request Image Scan`, with the file `image-scan-pr.yml` and the job `devcontainer-image-scan` as the other
sections name them, goes after it and names the trigger, the paths, the scan, the category and the skip of the release
pull request.

## Risks / Trade-offs

- **The path list drifts from `ci.yml`** → a path added to `IMAGE_CONTENT_PATHS` and not to `paths` makes the check
  `neutral` again. Mitigation: the pre-commit hook `image-scan-paths`, the spec scenario that names it, and the post-merge check.
- **A fork pull request fails the job** → the token of a fork pull request holds no `security-events: write`, so
  `upload-sarif` fails. `.github/workflows/ci.yml:467-478` gives its image jobs no fork guard either, so the exposure
  equals today's, and the repository takes pull requests from its own branches.
- **Each image pull request waits about 84 s more** → the devcontainer job of the Image Rescan took 84 s on 2026-12-04
  (run 47269401227), under the 5 min plus 1 min of AGENTS.md rule 5.
- **A pull request that changes only `.devcontainer/` scans no devcontainer image** → the decision above records it; the
  release and the weekly rescan still scan the image.

## Rejected alternatives

### One shared SARIF category for all Trivy image scans

GitHub overwrites the earlier results of the same tool and category, and two uploads of one category in one workflow
run fail the run. The release uploads 5 categories in one run (`.github/workflows/publish.yml:272-275`, `:389-390`),
and the rescan uploads 4 in one run (`.github/workflows/image-rescan.yml:34`, `:49-55`). One category would fail the
release and let the weekly scans replace each other.

### The scan on every pull request

A pull request that changes no image input uploads no other Trivy category (`.github/workflows/ci.yml:486-505`), so an
upload of `trivy-image-devcontainer` alone gives `3 configurations not found` on each pull request that changes only
`docs/`, `k8s/` or `openspec/changes/`. That is the defect this item removes, on another set of pull requests.

### A job of `ci.yml` with a `dorny/paths-filter` step, or with `needs: service-image`

`paths` is a filter of a whole workflow, so a job of `ci.yml` would start a runner on each push and wait in the queue,
as `docs/SDLC.md:225` says. A job that needs `service-image` and reads its `changed` output starts only after the
service image, its smoke test and its scan end, which adds about 84 s to the end of each image pull request.

### A `pull_request` trigger on `.github/workflows/devcontainer-image.yml`

Its build job holds `timeout-minutes: 20` and the comment "About three times its longest run of 416 s"
(`.github/workflows/devcontainer-image.yml:22-27`), above the 6-minute limit of the DevContainer pull request job
(`openspec/specs/ci-devcontainer-image/spec.md`) and the 5 min plus 1 min of AGENTS.md rule 5 (#8090).

### Stop the devcontainer upload on `main`

It lowers the coverage of the published image: `publish.yml` and `image-rescan.yml` would stop reporting the findings
of the devcontainer image that ships.

### Keep the stale `trivy-image-uv-seed` configuration

Each pull request would keep ending `neutral` for an image that no longer exists. `grep -rn uv-seed .github/` exits 1,
so no workflow uploads it again.

## Migration Plan

1. Merge the pull request with the new workflow, the spec deltas and the document.
2. The implement step reads the census and deletes the analyses of `trivy-image-uv-seed` on `refs/heads/main` one at a
   time.
3. After the merge, an agent dispatches the new workflow on `main` and reads the new analysis of
   `trivy-image-devcontainer` on `refs/heads/main`.
4. A later pull request that changes an image input proves the end state: its `Trivy` check ends `success` or `failure`
   and its title holds no `configurations not found`. The post-merge check reads it.

No rollback step: the deletion removes the record of an image that no workflow uploads, and a revert of the workflow
returns the check to `2 configurations not found` at most.

## Open Questions

- The `Purpose` of `openspec/specs/ci-devcontainer-image/spec.md` still says that the workflow runs "where an image
  input changes, and daily". #9137 removed both triggers and left the `Purpose`. A delta cannot change a `Purpose`: the
  archive prints "delta Purpose ignored ... Edit the spec directly to change it". This change leaves it, and its
  requirements carry the current trigger. A person decides whether to edit the `Purpose` directly.
- Whether a pull request that changes only `.devcontainer/` should scan the published devcontainer image, at the cost of
  a `neutral` check or of three image builds. This change does neither.
