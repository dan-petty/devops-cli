# Design

## Decisions

- **The guard is a job of `.github/workflows/publish.yml`, not of `.github/workflows/release.yml`.** `RELEASE_CYCLE.md` gives `release.yml` to the repository template of `github-workflows` and says that `copier update` writes it again, and it names `publish.yml` as the file of this repository. The builds of the release are the job `image` and the job `devcontainer-image` of `publish.yml`, so the guard sits in front of both and a template update keeps it.
- **The guard reads the releases of the tag with one paged read.** It runs `gh api --paginate "repos/$REPOSITORY/releases?per_page=100" | jq -s 'add'`, so the pages of the list become one array before the filter, and a page of 100 releases covers about 25 days at the 4 releases a day that `RELEASE_CYCLE.md` allows. The release of the run is among the newest of that list.
- **The guard writes `published` to its job output, and each image job states the whole condition.** The condition is `!cancelled() && needs.guard.result == 'success' && needs.guard.outputs.published != 'true'`. The `needs.guard.result` part is no decoration: with `!cancelled()` alone, a failed guard gives an empty output, the comparison passes and the build starts. The comment at the head of `publish.yml` says why no job states a bare `success()`.
- **The guard holds `contents: write`, which the delete of a release needs, and no other scope.** The caller grants `contents: write` to the job `publish` of `.github/workflows/release.yml`, so the guard keeps a permission that the call holds. The guard checks out no repository, so it packs no file and restores no cache.
- **One job deletes the draft and stops the run, in one read of the releases.** A second cleanup job would read the same list again and could disagree with the guard about the state of the tag.
- **The tag and the repository reach the run block through the environment.** No expression reaches a run block, which `tests/invariants/test_workflow_contracts.py` refuses, and which zizmor refuses as template injection.
- **The publication of a version that is not published keeps its order.** The guard passes, each image job runs, and the job `assets` publishes the release after the upload.

## Rejected alternatives

- **A guard job in `.github/workflows/release.yml`.** `RELEASE_CYCLE.md` says "Do not edit `release.yml` by hand", because `copier update` writes the file again from the template of `github-workflows`, so the next template update would drop the guard. The two builds that the guard must stop are in `publish.yml`.
- **A guard on the commit of the tag.** A re-run, and the merge of a second release pull request for one version, name the same commit of a published version, so such a guard passes and the run fails again on the immutable release, with the HTTP 422 of the report.
- **A concurrency group alone.** `.github/workflows/release.yml` already holds `group: release` with `cancel-in-progress: false`, so the second run of v0.264.1 waited for the first and then built and published. A group serializes two runs and skips neither.
- **Deleting a draft by its tag, as `gh release delete v0.264.1` does.** The published release and the draft hold the same tag, so the tag names two releases and the command takes one of them. The route `repos/<owner>/devops-cli/releases/<draft-id>` names one release.
- **Cancelling the run in progress.** A cancel can stop a run after it attaches the files and before `gh release edit "$TAG" --draft=false`, which leaves a draft with files and no publication.
