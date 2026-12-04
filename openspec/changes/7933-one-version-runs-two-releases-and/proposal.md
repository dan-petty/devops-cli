# Proposal: #7933

## Why

Release v0.264.1 ran two times on 2026-11-30, once from the pull request of commit c0b3dd0b and once from the pull request of commit 7bda220c. The git tag and the published release are at c0b3dd0b.

- The run for 7bda220c, 46489323868, built the images again and moved each image tag `v0.264.1` to a new digest.
- That run failed at the step `Attach the Packages and Publish the Release` with `HTTP 422 ... Cannot delete asset from an immutable release`.
- A draft release `v0.264.1` remains, with target 7bda220c.

release-please made the release at 18:45:49 and found only v0.264.0 at 18:45:55, then made a second release pull request at 18:46:05. The publication read no release of its tag, so it could not tell a version that was published already: it built each image, moved each tag and uploaded the files again, and the immutable release refused the upload.

## What Changes

- The job `guard` is the first job of `.github/workflows/publish.yml`. It reads the releases of the tag of the run. The reason: a run of a published version must not build or move an image tag.
- When a published release holds that tag, the guard deletes each draft release of the tag and stops the run. Each image job needs the guard, so no image builds, no tag moves and no file reaches the release.
- When the tag holds no published release, the guard passes and each job of the publication runs unchanged.
- `RELEASE_CYCLE.md` describes the guard and its place in the order of the publication.
- The four criteria of the issue map to the tasks. Criterion 1, the static checks of the release workflows, is task 1.1 for the changed file `publish.yml`; the plan does not edit `release.yml`, for the reason in `design.md`. Criteria 2 and 3, the guard job succeeds and the build jobs skip on a published version, are the contract test of task 1.2 and the live read of the jobs of the first release run after the merge. Criterion 4, no draft release of a published tag remains, is the live read of the releases after that run. The live reads are in Feasibility.

## Capabilities

No capability changes. The change edits a workflow and a document, and it adds no `devops` command, option or message. `.openspec.yaml` sets `skip_specs: true`.

## Impact

- A release run of a published version ends at `Publish / Guard the Published Version` with no build, and the run reports success.
- A draft release of a published tag goes away at the next release run, so no such draft remains after that run.
- The draft `v0.264.1` of the report is not a task of this change. After the merge, an agent deletes it with `devops gh api -X DELETE repos/<owner>/devops-cli/releases/463803773`, because its tag holds a published release. An agent can do this step with a command. The issue text says that a person must do it. If the owner wants a person to do it, the owner says so on this pull request.
- The draft `v0.232.8` is out of scope. Its tag has no published release, so the guard leaves it.
- A release run of a version that is not published is unchanged.
- No product code, no command and no manifest changes. The only test change is one contract test in `tests/invariants/test_workflow_contracts.py`.

## Feasibility

- The report is not checked against GitHub: the plan run held no GitHub access, so it read no release run and no release. The run ids, the log lines and the release ids are the data of the issue.
- A later read of `devops gh api "repos/<owner>/devops-cli/releases?per_page=100"` shows three draft releases. They are `v0.264.1` (id 463803773, its tag holds a published release), `v0.232.8` (no published release) and `v0.279.7` (a release in progress).
- The probe lines confirm the files that the report names. Each of these paths is a file of the staging commit: `.github/workflows/release.yml`, `openspec/specs/release-publication/spec.md` and `openspec/specs/release-concurrency-and-renovate/spec.md`.
- `git grep -n "gh release" -- .github/workflows/` in this run prints two lines, both in `.github/workflows/publish.yml`: `gh release upload --clobber "$TAG" dist/*.whl dist/*.tar.gz dist/SHA256SUMS.txt` and `gh release edit "$TAG" --draft=false`. No workflow of the repository reads a release of the tag, so a run of a published version builds each image again and uploads again.
- `git grep -n "release_created" -- .github/workflows/` in this run prints one line of `.github/workflows/release.yml`, the condition of the job `publish`, which calls `publish.yml`. The same file holds `concurrency:` with `group: release` and `cancel-in-progress: false`, so a second run of one version waits for the first and then publishes the same version.
- `RELEASE_CYCLE.md` gives `release.yml` to the repository template and says that `copier update` writes it again. The same page names `publish.yml` as the file of this repository. The two build jobs of the release, `image` and `devcontainer-image`, are in that file.
- The plan run applied the planned edit to `.github/workflows/publish.yml` in the working tree. It ran the two checks of group 1 and reverted the file. `uv run devops ci --check --only actionlint,zizmor` passed (actionlint 1.99s, zizmor 4.30s). `uv run devops ci test tests/invariants/test_workflow_contracts.py` passed 30 tests.
- The plan run ran the guard script against two fixture release lists in a shell. For `v0.264.1`, with one published release and one draft of the tag, it deleted the draft and printed `published=true`. For a tag with a draft only, it deleted nothing and printed `published=false`.
- The guard reads the newest 100 releases with one call, so it sees the same set as the read above.
- The plan decides the one member that the report names. An agent deletes the draft `v0.264.1` after the merge, and the guard removes each later member at the next release run.
- The implementation runs three checks against the real system:
  - `uv run devops ci --check --only actionlint,zizmor` gives the static checks of the workflows.
  - `uv run devops ci test tests/invariants/test_workflow_contracts.py` gives the contract of each job.
  - `devops gh api repos/<owner>/devops-cli/actions/runs/<run-id>/jobs` gives the jobs of the first release run after the merge. It names the guard job and the conclusion of each image job.

## Existing Tool Considered

The alternatives check of 2026-12-04 in the issue body records the verdict `none`. It read two maintained release actions: release-please (Apache-2.0, last activity 2026-12-03) and softprops/action-gh-release (MIT, last activity 2026-11-30). It found no tool that stops a duplicate release run or deletes a stale draft release. Both actions only create or update a release.

The change keeps release-please, which makes each release, as ADR 0013 requires. It uses the `gh` command that the runner already holds (version 2.106.0 here) for the read and the delete of the guard. It builds no action and no product code. The cost to build is no token and no elapsed time. The cost to keep is the guard job of about 40 lines, which actionlint and zizmor judge on each pull request.

## Dependencies

- No open item blocks this change: no plan of an open issue creates `.github/workflows/publish.yml` or `RELEASE_CYCLE.md`.
