# Release cycle — devops-cli

This page is for the person who releases `devops-cli`. [release-please](https://github.com/googleapis/release-please) makes every release from `main`. On each push to `main` that opens or updates a release pull request, the release workflow turns on GitHub auto-merge with the release App token (#6851), and GitHub merges it when its checks pass. A person can merge it at any time or hold it with the label `hold-release` ([Automatic Merge](#automatic-merge)). release-please writes `CHANGELOG.md`, `.release-please-manifest.json` and the version lines, so nobody edits those by hand. Agents change the release workflows and their configuration only through ordinary pull requests.

## How the Release pull request is made

1. Every pull request into `main` has a [Conventional Commit](https://www.conventionalcommits.org/) title, and the squash commit takes it ([`CONTRIBUTING.md`](CONTRIBUTING.md)).
2. On each push to `main`, the `Release` workflow ([`release.yml`](.github/workflows/release.yml)) calls the reusable release workflow of the library `github-workflows`. Its job `Release / Release Please` runs [release-please-action](https://github.com/googleapis/release-please-action). It opens one release pull request, or updates the one that is open.
3. release-please derives the version from the titles merged since the last release. The release pull request holds that version, the new section of `CHANGELOG.md`, `.release-please-manifest.json` and the version lines of `pyproject.toml` and `uv.lock`.
4. The release pull request shows the same required checks as every pull request. It runs no test shard: its `Tests & Coverage` passes when `Tests & Coverage` passed in the push run of `main` that it is based on ([ADR 0043](docs/adr/0043-required-checks-and-main-ruleset-gate-merges.md)). First, the job `Tests on Main` runs `devops_cli.release.release_files` from the base commit and fails if the pull request changes any path outside the release-please file set, while a clean release pull request keeps its automatic merge; then it waits for the push run of `main` to end.

## Release Workflow files

| File | Owner | Content |
| :--- | :--- | :--- |
| [`release.yml`](.github/workflows/release.yml) | The repository template of `github-workflows` | The call of the release workflow of the library, at a pinned commit, and the call of `publish.yml` for a release |
| [`publish.yml`](.github/workflows/publish.yml) | This repository | The jobs that publish a release |
| [`release-image.yml`](.github/workflows/release-image.yml) | This repository | The three jobs of one image of the `Dockerfile` |

Do not edit `release.yml` by hand. `copier update` writes it again from the library and from the answers of `.copier-answers.yml` ([`CONTRIBUTING.md`](CONTRIBUTING.md), Template Updates).

## Merge by hand

A person can merge the release pull request at any time, and must do so when `hold-release` or a disabled auto-merge keeps the workflow from merging it.

1. Open the release pull request. Its title names the version.
2. Read the version and the new changelog section. Make sure that they agree with what merged.
3. Make sure that all required checks pass.
4. Squash-merge the pull request in the GitHub web UI.

## Automatic merge

On each push to `main` that opens or updates a release pull request, the step `Enable auto-merge on the release pull request` of the job `Release / Release Please` turns on auto-merge with the release App token (#6851), unless the pull request carries the label `hold-release`. GitHub merges it when the required checks and the rules of the `main` ruleset pass. If they already passed, GitHub merges it at once. The App token does it, because a merge that `GITHUB_TOKEN` makes starts no workflow, and then no run creates the release.

To hold a release, set the label `hold-release` on the release pull request and turn auto-merge off one time (**Disable auto-merge** in the GitHub web UI) before its checks pass. Each later push to `main` leaves auto-merge off while `hold-release` is set. To release again, remove `hold-release` and either merge the pull request by hand or wait for the next push to `main`.

The job `Tests on Main` runs `devops_cli.release.release_files` from the base commit to verify that the compare diff of `main` and the head commit modifies only `.release-please-manifest.json`, `CHANGELOG.md`, `pyproject.toml` and `uv.lock`, and adds, removes or renames none of them. The job reads the files of the compare diff with `gh api` and gives them to the command as a JSON file. The command sends no request (#11144). It reads the compare diff rather than the pull request file list, because that list can hold files of `main` after the merge base moves (#5388).

## What the merge publishes

The `Release` run of the merge creates the tag and the GitHub release as a draft (`draft` and `force-tag-creation` in `release-please-config.json`). Then its job `Publish` calls [`publish.yml`](.github/workflows/publish.yml) with the release tag and the commit that the tag names. A run that creates no release shows one skipped job `Publish`.

The job `Publish / Guard the Published Version` runs first. It reads the newest 100 releases from GitHub. When the tag of the run has a published release, each image job, `Publish / Upload Release Assets` and `Publish / Tag the Images and Publish the Release` skip, so a duplicate release run builds no image and moves no image tag (#7933).

The repository has immutable releases, which `devops repos onboard` turns on: a published release takes no more files, and its tag cannot move. So the release is a draft while `Publish / Upload Release Assets` attaches its files and the image jobs run. Then `Publish / Tag the Images and Publish the Release` puts the release tag and `latest` on each image that passed its jobs and publishes the release, a few seconds later. It reads no result of the image jobs, so a failed image job leaves no draft (#10831). A consumer that pins a release and its images moves them in one change and checks that they agree, as dan-petty/homelab does with one Renovate group and `make k8s-parity`. Renovate reads the release and the tag of each image on its own, so one job moves them all a few seconds apart, and a Renovate run seldom sees only one part of a release (#10857). These jobs publish:

| Job | Publishes |
| :--- | :--- |
| `Publish / Build DevContainer Image`, `Publish / Smoke-Test DevContainer Image`, `Publish / Attest & Tag DevContainer Image` | `ghcr.io/dan-petty/devops-cli/devcontainer`, tagged with the release tag and `latest` |
| `Publish / Service Image / Build`, `Publish / Service Image / Verify`, `Publish / Service Image / Attest`, `Publish / Tag the Images and Publish the Release` | `ghcr.io/dan-petty/devops-cli/service`, tagged with the release tag and `latest` |
| `Publish / Runner Image / Build`, `Publish / Runner Image / Verify`, `Publish / Runner Image / Attest`, `Publish / Tag the Images and Publish the Release` | `ghcr.io/dan-petty/devops-cli/runner`, the image of the implement Job, tagged with the release tag and `latest` |
| `Publish / MCP Server Image / Build`, `Publish / MCP Server Image / Verify`, `Publish / MCP Server Image / Attest`, `Publish / Tag the Images and Publish the Release` | `ghcr.io/dan-petty/devops-cli/mcp-server`, the image of Deployment `mcp-server`, tagged with the release tag and `latest` |
| `Publish / Upload Release Assets` | Calls `dan-petty/github-workflows/.github/workflows/python-dist.yml` to build and attest the wheel and the sdist (verify with `gh attestation verify`), and attach them with `SHA256SUMS.txt` to the draft release |
| `Publish / Tag the Images and Publish the Release` | The release tag and `latest` of each image that passed its jobs, then the release |

The `Build` job of an image builds the image one time and pushes it by digest, with no tag. The `Verify` job pulls that digest, runs [`.github/actions/image-smoke`](.github/actions/image-smoke/action.yml) (the same smoke definition that `image.yml` runs on [`smoke.Dockerfile`](smoke.Dockerfile) and [`.github/scripts/image-smoke.sh`](.github/scripts/image-smoke.sh)), and scans it. The `Attest` job attests the digest and copies the OCI index annotations onto the attestation referrers index `sha256-<digest>` so the GHCR package page shows them. Then it uploads the artifact `release-image-<image>`, which names the digest and its tags. The job `Publish / Tag the Images and Publish the Release` reads each artifact, puts the release tag and `latest` on each digest, and checks that each tag names that digest. Each image goes through its own three jobs of [`release-image.yml`](.github/workflows/release-image.yml), so a failed job of one image stops no job of another image. A digest that fails `Verify` gets no artifact and no tag, and Image Updater reads only `latest`, so that digest reaches no cluster.

Renovate of dan-petty/homelab then moves the pins of the Service, runner and MCP server images to the release, and Argo CD syncs them ([`docs/CLUSTER.md`](docs/CLUSTER.md#service-image-updates), Service Image Updates).

### Signer of each image

The build provenance of each image names the workflow of this repository that signed it, at `refs/heads/main`.

| Image | Signer workflow |
| :--- | :--- |
| `devcontainer` | `.github/workflows/publish.yml` |
| `service`, `runner`, `mcp-server` | `.github/workflows/release-image.yml` |

A `devcontainer` image of a release from before #7980 has the signer `.github/workflows/release.yml`.

To verify one image with the GitHub CLI, give the signer of the table. `<owner>` is the owner of this repository.

```bash
gh attestation verify oci://ghcr.io/<owner>/devops-cli/devcontainer:latest \
  --repo <owner>/devops-cli \
  --cert-identity https://github.com/<owner>/devops-cli/.github/workflows/publish.yml@refs/heads/main
```

## When a publish Job fails

1. Open the failed `Release` run in the **Actions** tab of the repository.
2. Read the log of each failed job. Look at the result of the job `Release / Release Please`.
3. If the cause is in the repository, fix it in a pull request into `main`. The fix ships in the next release.
4. If the job `Release / Release Please` also failed, do not click **Re-run failed jobs** first. Follow [The Release Job Also Failed](#the-release-job-also-failed).
5. If the cause is outside the repository, such as a registry outage or a connection reset, click **Re-run failed jobs**. Do not re-run an image job when a newer release is published: the re-run also runs `Publish / Tag the Images and Publish the Release`, which moves `latest` of each image back to the older release. The jobs that passed keep their results. A re-run of a `Verify` job pulls and scans the same digest again. GitHub also runs each job that needs a failed job.
6. If the scan of an image finds a vulnerability that a new package outside the repository fixes, open the `Build` job of that image and re-run that job. GitHub also re-runs the `Verify` and `Attest` jobs of the image and `Publish / Tag the Images and Publish the Release`, so `Verify` scans the new digest and the release tag names it.
7. When only `Publish / Link Project Review` (`review-link`) fails, the release stays published. A re-run of the failed job runs `review-link` again and writes the link into the release body.

The draft advisories of a release publish only when each job of `Publish` passed, also when the release is already public.

Do not use **Re-run all jobs**: release-please then runs again, finds no release to create, and the run skips `Publish`.

### The Release Job also failed

release-please can report a release and then fail, for example at the next release pull request. The run then publishes, and no later run reports that release. If a publish job fails in such a run, keep the outputs of the failed release job:

1. Do not click **Re-run failed jobs** or **Re-run all jobs**. The release job then runs again and finds no new release, so the run skips `Publish`.
2. Open one failed publish job and re-run only that job. GitHub also runs each job that needs it.
3. Wait for the end of that attempt. Then do step 2 for the next failed publish job.
4. After each job of `Publish` passed, click **Re-run failed jobs** to run the release job again. The next push to `main` does the same work.

### A Release that stays a draft

A release stays a draft only when `Publish / Upload Release Assets` or `Publish / Tag the Images and Publish the Release` fails, or when `Release / Release Please` fails after it created the draft and reports no release. The tag exists in each case. Until the publication, the release is not the latest release, and the roadmap Service comments no `Released in <tag>`. A tool that reads the published releases, such as Renovate, does not see it.

When the release job fails and the run shows one skipped job `Publish`, the run built no package file and no image. Look at the labels of the release pull request:

- With the label `autorelease: pending`, each `Release` run tries the release again. Delete the draft, which keeps the tag, and then click **Re-run failed jobs**. The re-run creates the draft again and runs the publish jobs. With no deletion, a second draft for the same tag can result.
- Without that label, no run creates this release again. Publish the draft by hand (step 2), or delete it.

When `Publish / Upload Release Assets` fails:

1. Click **Re-run failed jobs** ([When a Publish Job Fails](#when-a-publish-job-fails)). The upload replaces the files that the draft already holds, and `Publish / Tag the Images and Publish the Release` then publishes. A re-run uses the workflow file of the failed run, so a later fix of the workflow does not apply to it. Never use **Re-run all jobs**: release-please finds no release to create, so the run skips `Publish`.
2. Publish the draft by hand, in the GitHub web UI under **Releases**, when no re-run can publish it. Before that, put the release tag and `latest` on each image, because `Publish / Tag the Images and Publish the Release` skipped: download the artifacts `release-image-*` of the run, which it keeps 7 days, and for each image run `docker buildx imagetools create --tag <image>:<tag> --tag <image>:latest <image>@<digest>` with the files `image`, `digest` and `tags` of its folder. When a newer release is published, put on no `latest`. After the publication, no file can be added or replaced. If the upload of the last run passed, publish the files as they are. If not, make all three files from one build: delete each file that the draft holds, check out the tag, run `uv build --clear`, run `cd dist && sha256sum -- * > SHA256SUMS.txt`, and attach the wheel, the sdist and `SHA256SUMS.txt`. Without `--clear`, `dist/` can keep old builds, and the checksum file lists them. When a newer release is published, clear **Set as the latest release**.
3. The publication can fail with HTTP 403 or 404 when the files under `.github/workflows/` on `main` differ from those of the release commit. GitHub then asks for the `workflows` permission, which `GITHUB_TOKEN` cannot have ([Update a release](https://docs.github.com/en/rest/releases/releases#update-a-release)). A re-run fails the same way, so publish by hand.

## Versioning policy

### Pre-1.0 alpha lifecycle & zero backwards compatibility guarantee
`devops-cli` is active **alpha software** prior to release `1.0.0`:
- **Zero Backwards Compatibility Guarantee**: Until at least release `1.0.0`, there is **no intention of maintaining backwards compatibility**. Breaking changes, interface evolutions, parameter alterations, and schema redesigns may occur across any release cycle without legacy shims.
- **Zero Legacy Remnants**: The codebase must remain clean of legacy references, obsolete shims, deprecated aliases, and vestigial fallback paths at all times so that it can reach architectural maturity at a reasonable rate.
- **Clean Solutions Over Zombie Code**: Features and interfaces are designed cleanly for current and future needs rather than burdened with compatibility workarounds.

### Post-1.0 semantic versioning & enterprise change management
Any version released after `1.0.0` will strictly adhere to [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html) (`MAJOR.MINOR.PATCH`):
- **MAJOR (`X.0.0`)**: Incompatible API or breaking CLI command syntax changes.
- **MINOR (`X.Y.0`)**: Backward-compatible new functionality (e.g., new subcommands, security scanners, or FastMCP tools).
- **PATCH (`X.Y.Z`)**: Backward-compatible bug fixes, performance optimizations, or prompt refinements.
- **Change Management Best Practices**: Post-1.0 releases will utilize all enterprise change management mechanisms, including runtime feature flags, structured multi-release deprecation warnings (emitted for at least one minor release cycle before removal), and automated migration tooling.

The decision record is [ADR 0067](docs/adr/0067-release-please-arms-auto-merge-without-a-poller.md).
