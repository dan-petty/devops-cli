# Design

## Decisions

- **Start the image checks with the native `on.pull_request.paths` allow-list in `.github/workflows/image.yml`.**: GitHub starts no runner for a pull request that changes none of the paths (`docs/SDLC.md`, rule `Where a Check Runs`). The `.md` files under `src/` and `README.md` stay image inputs, so the list is an allow-list. The list starts from the old `IMAGE_CONTENT_PATHS` of `ci.yml`, with `image.yml` in place of `ci.yml`, and adds `docker-bake.hcl` and `.github/scripts/image-smoke.sh`.
- **Keep `.github/actions/image-scan/**` and `.github/actions/image-smoke/**` in the list.**: `.github/workflows/image-scan-pr.yml:67` calls `./.github/actions/image-scan`, and the hook `image-scan-paths` requires that the two lists are equal. A shorter list in both files would stop the scan of the DevContainer image on a change of that action.
- **Put the image jobs in the reusable workflow `dan-petty/github-workflows/.github/workflows/image.yml` at the commit of `v0.22.3`, with the tag in a comment.**: The owner decision of 2026-12-01 puts each workflow that uses an external action in the library. `.github/workflows/ci.yml:212` pins `lint.yml` in the same form. `v0.22.1` is the first release that passes `--config /dev/null`, `--scanners vuln` and `--ignore-unfixed` to Trivy. `v0.22.2` is the first release that gives each target its own Trivy cache, so the two scans of `Runner Image` take no shared lock (dan-petty/github-workflows#272). `v0.22.3` is the first release with the input `gate-severity` (dan-petty/github-workflows#275).
- **Pass `gate-severity: CRITICAL` in both jobs.**: `main` fails an image scan on a CRITICAL finding only (owner decision of 2026-12-16 on #10308), and the Service image holds HIGH findings in `gh`, `helm` and `kubectl`. The SARIF and the job log keep each HIGH finding.
- **Accept the builder container of the reusable workflow.**: It sets up a Buildx builder and loads each image as a tar file. In run 49698598592 the copy took 60.6 s for the runner image and 19.8 s for the service image, and each job stayed under 4 minutes. dan-petty/github-workflows#277 removes the copy.
- **Use one bake file with three targets, and one call for each job.**: A reusable workflow has a fixed list of steps, so it builds the targets of one bake file in one job. `Service Image` builds `service`. `Runner Image` builds `runner` and `mcp-server` and passes `report-only-targets: runner`, so the scan of the runner image only reports, as before.
- **Read the cache reference from the variable `GITHUB_REPOSITORY`.**: Bake takes a variable from the environment variable of the same name, and the runner sets it. So the file holds no repository name. With `GITHUB_REPOSITORY` unset the target has no `cache-from`, so a local build reads no registry.
- **Move the container, size and PID 1 checks to `.github/scripts/image-smoke.sh`, and run it from the action and from the workflow.**: The library workflow takes a shell command as `smoke-command`. `release-image.yml` calls the action, so the action runs the same script and the two paths keep one definition.
- **Pass the limits as inputs: 12 minutes for the service job, 18 for the runner job, 12 for the build step and 4 for the scan step.**: A job that calls a reusable workflow cannot set `timeout-minutes`.
- **Grant `contents: read` and `security-events: write` to each job, and `permissions: {}` at the top.**: The jobs read the repository and upload SARIF. A called workflow can only lower the permissions of its caller.
- **Keep the condition that skips a release pull request of this repository on each job.**: `docs/SDLC.md` says that each job that no rule of `main` reads skips a branch that starts with `release-please--`.
- **Edit the living specs in place, with no delta (`skip_specs: true`).**: The change is a change of CI workflows. The proposal names the two requirements that change more than a workflow name.
- **Add `.gitleaks.toml` and `python/copier.txt` to the path list.**: `Dockerfile` copies the first and bind-mounts the second. The old list missed both, and the list is now the trigger.
- **Accept that no pull request check runs the steps of `.github/actions/image-smoke`.**: The library workflow takes a shell command, not an action. A pull request runs the same `smoke.Dockerfile` stages and the same script. Only the release runs the lines of the action that build a stage.
- **Leave the dispatch of `devops pr update --dispatch-ci` at `ci.yml`.**: The image jobs are not required checks. #10333 holds the dispatch of `image.yml` for a head that changes an image input.

## Rejected alternatives

- **The deny-list `['**', '!docs/**', '!openspec/**', '!**/*.md', '!k8s/**']`.**: `!**/*.md` leaves out the `.md` files under `src/` (`git ls-files 'src/**/*.md' | wc -l` prints 136) that `Dockerfile` copies with `COPY src/ ./src/`. It also leaves out `README.md`. And `**` starts the jobs on a change of `tests/` only, which the old jobs skip.
- **`dorny/paths-filter` or a `git diff` step.**: A filter in a step starts a runner on each push and needs `fetch-depth: 0`. `docs/SDLC.md` names this as the cost to remove.
- **Local jobs in `image.yml`.**: The action pins (`docker/bake-action`, Trivy, `upload-sarif`) stay in this repository. This breaks the owner decision of 2026-12-01.
- **A composite action that wraps the build steps.**: The owner decision asks for a reusable workflow, not for a wrapper.
- **Copy the smoke checks into `image.yml`.**: Two copies drift, and `release-image.yml:182` keeps its own call of the action.
- **Keep the default gate of the library and add ignore entries.**: #10309 removed the entries of the HIGH findings. Each new release of a tool adds entries.
- **Pin the library at `v0.21.0`.**: The scan of that release fails on unfixed OS findings and on the secret scanner (`dan-petty/github-workflows#269`), as the first draft pull request showed.
- **Keep the hook `image-scan-paths` on `IMAGE_CONTENT_PATHS` of `ci.yml`.**: `ci.yml` has no image job after the change, so the hook fails on `test -n "$jobs"`.

## Unchanged references

- ADRs and `CHANGELOG.md`: they record the old job names as history. The change edits none of them.
