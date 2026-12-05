# Design

## Context

See proposal.md, Why. The job `fail-to-pass` of `.github/workflows/fail-to-pass.yml` has three steps: the checkout, `Set up uv toolchain` and `Replay changed tests against base`. The last one runs `uv run devops test fail-to-pass --base "origin/${BASE_REF}"`, which replays the changed test files with the `pytest` of the checkout on the base tree and on the head tree.

A test that carries `@pytest.mark.live("<binary>")` skips when the binary is absent: `tests/conftest.py:1447-1450` adds `pytest.mark.skip(reason=f"{missing} is not installed")`. The replay prints each result as `{status} on base: {test_id}{detail}` (`src/devops_cli/lang/en/messages.py:2567`), so a skipped case shows as `skipped on base: ... (promtool is not installed)` and counts as no proof.

The job `Tests & Coverage (shard n of 6)` of `.github/workflows/ci.yml` already gives its runner `promtool` with two steps, and it stays on the runner host. `.github/actions/devtools-commands` copies a single-file command of the devtools image, which `.devcontainer/Dockerfile` pins by tag and digest, and caches the directory under a key that names the runner, the digest and the sorted command names (`action.yml:28-42`).

## Goals / Non-Goals

**Goals:**

- The job `fail-to-pass` holds `promtool` on `PATH` before it replays the changed tests, so a changed promtool case runs on base and on the head.
- The job names no version of its own, and it adds no download and no second pin.
- The two new steps match the steps of the shard job, so one person reads one form.

**Non-Goals:**

- Giving the job the other binaries that a live mark names (`openspec`, `kubectl`, `jq`, `copier`). The issue names `promtool` alone, and this change adds no other binary.
- Changing the `paths` filter, the `if`, the report of the replay, or the rule of what counts as proof.
- Removing a `live` mark from a test.
- Raising the job limit or adding a step limit.

## Decisions

- **Copy `promtool` with `./.github/actions/devtools-commands` in a step, then write the directory to `GITHUB_PATH` in the next step.** The action is the one source of the tools of the image (README.md, "One Source of Tools"), and it names no version. The two steps come after `Set up uv toolchain` and before `Replay changed tests against base`: the action needs the checkout, which `action.yml:6-8` states, and `GITHUB_PATH` affects only the steps after the step that writes it.
- **Name `promtool` alone in `commands`.** The cache key of the action is `devtools-bin-${RUNNER_OS}-${RUNNER_ARCH}-${digest}-${names}` (`action.yml:40-42`), and the shard job names `promtool` alone (`ci.yml:226`). The two jobs therefore read one cache entry, and a hit in one serves the other.
- **Keep `timeout-minutes: 20` and set no step limit.** `tests/invariants/test_workflow_contracts.py:38-57` fails a step limit that is not under the limit of its job, and #6416 measured 35 s to 61 s for the copy step on a cache miss (archive `2026-11-20-6416-tool-jobs-in-devtools`, Feasibility). The replay keeps its present share of the limit.
- **Write the two steps with the comment of the shard job.** `ci.yml:217-221` states why the job copies promtool, and `tests/support/promtool.py:3-5` and `docs/CLUSTER.md:191` already name that action as the source of the binary. The comment of the new steps names the replay that the binary serves.

## Rejected alternatives

- **Download the Prometheus release tarball in a step.** The repository holds no tool version, digest or checksum of its own (README.md, "One Source of Tools", #4363), and the action states that it names no version (`action.yml:6-7`). A tarball adds a version to pin, a digest to check and a network download to each run, and a cache miss would then fail at the network rather than at a pinned image.
- **Run the job in the devtools image (`container:` with the tag and the digest).** A container job pulls the whole image on each run (`docs/SDLC.md:225`), while the action restores a directory from the cache on a hit. The job also needs the checkout, `git fetch` of the base and the `uv` toolchain of `./.github/actions/setup-toolchain`, which run as they do now on the runner host.
- **Remove the `live("promtool")` mark from the tests.** The mark is what keeps a host without promtool from failing the suite: `tests/conftest.py:1447-1450` skips the test with `promtool is not installed`, and `docs/TESTING.md:145` states that the dashboard test skips where promtool is not installed. Without the mark, `Tests & Coverage` and each other job that runs the suite would fail on a host without the binary, and a person could not run the suite on such a host.
- **Add the test paths to the `paths` filter of the workflow.** The filter reads `src/**/*.py` on purpose: `.github/workflows/fail-to-pass.yml:3-10` states that a change to a test alone gives no proof on base (#6207), and `CONTRIBUTING.md`, "Fail-to-Pass Evidence", says that a fix that changes only other tests gets no check.
- **Name `promtool kubectl` in `commands`.** The key would differ from the key of the shards (`action.yml:40-42`), so the job would build and save a second entry of the image for three `kubectl` tests that no fix of this change names.

## Risks / Trade-offs

- The first run after the digest of the image moves takes the cache miss: the action builds the `devtools-bin` stage and pulls the image, 35 s to 61 s (#6416). → The job limit of 20 minutes holds, and a shard of the same pull request builds and saves the same key.
- A promtool case can still fail on the runner for a reason of its own, such as a fixture path. The replay then reports a failure, not a skip, and the check still refuses the fix. → The proof that the fix is accepted is the live check of the merged tree, which the task list records as a step for a person.
- The job grows by one step on a job that no rule of `main` requires (ADR 0043), so a slow copy delays no merge. → No threshold and no repository setting changes.

## Migration Plan

None. The workflow takes effect on the merge of the change, and the next run of the job restores or builds the cache entry. No state and no data move, and a revert is the removal of the two steps.
