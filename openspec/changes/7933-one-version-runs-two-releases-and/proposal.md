# Proposal: #7933

## Why

Release v0.264.1 ran two times on 2026-11-30, once from the pull request of commit c0b3dd0b and once from the pull request of commit 7bda220c. The git tag and the published release are at c0b3dd0b.

- The run for 7bda220c, 46489323868, built the images again and moved each image tag `v0.264.1` to a new digest.
- That run failed at the step `Attach the Packages and Publish the Release` with `HTTP 422 ... Cannot delete asset from an immutable release`.
- A draft release `v0.264.1` remains, with target 7bda220c.

release-please made the release at 18:45:49 and found only v0.264.0 at 18:45:55, then made a second release pull request at 18:46:05. The publication read no release of its tag, so it could not tell a version that was published already: it built each image, moved each tag and uploaded the files again, and the immutable release refused the upload.

## What Changes

- The job `guard` is the first job of `.github/workflows/publish.yml`. It reads the releases of the tag of the run.
- When a published release holds that tag, the guard deletes each draft release of the tag and stops the run. Each image job needs the guard, so no image builds, no tag moves and no file reaches the release.
- When the tag holds no published release, the guard passes and each job of the publication runs unchanged.
- `RELEASE_CYCLE.md` describes the guard, its place in the order of the publication, and the deletion of the draft `v0.264.1`.

## Capabilities

No capability changes. The change edits a workflow and a document, and it adds no `devops` command, option or message. `.openspec.yaml` sets `skip_specs: true`.

## Impact

- A release run of a published version ends at `Publish / Guard the Published Version` with no build, and the run reports success.
- A draft release of a published tag goes away at the next release run, so no such draft remains after that run.
- The draft `v0.264.1` of the report takes one person step: `devops gh api -X DELETE repos/<owner>/devops-cli/releases/<draft-id>` deletes it, because its tag holds a published release.
- A release run of a version that is not published is unchanged.
- No product code, no test, no command and no manifest changes.

## Feasibility

- The report is not checked against GitHub: this run holds no GitHub access, so it read no release run and no release. The run ids, the log lines and the release ids are the data of the issue.
- The probe lines confirm the files that the report names: The path `.github/workflows/release.yml` is a file of the staging commit. The path `openspec/specs/release-publication/spec.md` is a file of the staging commit. The path `openspec/specs/release-concurrency-and-renovate/spec.md` is a file of the staging commit.
- `git grep -n "gh release" -- .github/workflows/` in this run prints two lines, both in `.github/workflows/publish.yml`: `gh release upload --clobber "$TAG" dist/*.whl dist/*.tar.gz dist/SHA256SUMS.txt` and `gh release edit "$TAG" --draft=false`. No workflow of the repository reads a release of the tag, so a run of a published version builds each image again and uploads again.
- `git grep -n "release_created" -- .github/workflows/` in this run prints one line of `.github/workflows/release.yml`, the condition of the job `publish`, which calls `publish.yml`. The same file holds `concurrency:` with `group: release` and `cancel-in-progress: false`, so a second run of one version waits for the first and then publishes the same version.
- `RELEASE_CYCLE.md` gives `release.yml` to the repository template and says that `copier update` writes it again. The same page names `publish.yml` as the file of this repository, and the two build jobs of the release, `image` and `devcontainer-image`, are in that file.
- This run applied the planned edit to `.github/workflows/publish.yml` in the working tree, ran the two checks of group 1 and reverted the file: `uv run devops ci --check --only actionlint,zizmor` passed (actionlint 1.99s, zizmor 4.30s) and `uv run devops ci test tests/invariants/test_workflow_contracts.py` passed 30 tests.
- This run ran the guard script against two fixture release lists in a shell: for `v0.264.1`, with one published release and one draft of the tag, it deleted the draft and printed `published=true`; for a tag with a draft only, it deleted nothing and printed `published=false`.
- The count of the draft releases of a published tag is unverified in this run: no tool of the run lists the releases. The census command is `devops gh api repos/<owner>/devops-cli/releases?per_page=30`, and the guard reads the same set at the start of each release run.
- The plan decides the one member that the report names: the draft `v0.264.1` goes with a person step, because its tag holds a published release, and the guard removes each later member at the next release run.
- The first checks that the implementation runs against the real system, each with its command: `uv run devops ci --check --only actionlint,zizmor` for the static checks of the two workflow files; `uv run devops ci test tests/invariants/test_workflow_contracts.py` for the contract of each job; and `devops gh api repos/<owner>/devops-cli/actions/runs/<run-id>/jobs` for the jobs of the first release run after the merge, which names the guard job and the conclusion of each image job.

## Existing Tool Considered

The alternatives check of 2026-12-04 in the issue body records the verdict `none`. It read two maintained release actions, release-please (Apache-2.0, last activity 2026-12-03) and softprops/action-gh-release (MIT, last activity 2026-11-30), and it found no tool that stops a duplicate release run or deletes a stale draft release. Both actions only create or update a release.

The change keeps release-please, which makes each release, as ADR 0013 requires, and uses the `gh` command that the runner already holds (version 2.106.0 here) for the two reads and the delete of the guard. It builds no action and no product code, so the cost to build is no token and no elapsed time, and the cost to keep is the guard job of about 40 lines, which actionlint and zizmor judge on each pull request.

## Dependencies

- No open item blocks this change: no plan of an open issue creates `.github/workflows/publish.yml` or `RELEASE_CYCLE.md`.
