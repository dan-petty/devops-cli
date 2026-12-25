# Proposal: #11380

## Why
The required check `Static Analysis` of `main` failed at commit `d680ad8` (#11380). That check runs its static checks with `SKIP=openspec-validate,openspec-archived,vale-test make lint` (`.github/workflows/ci.yml:116`), and on the tree of this plan that command fails in the hook `ast-grep-scan` with exit code 124: the guard `timeout 10` of the hook (`.pre-commit-config.yaml:173`) ends the tool, because pre-commit starts the batches of files of that hook at the same time and each of them then crosses the guard.

## What Changes
- The hook `ast-grep-scan` of `.pre-commit-config.yaml` sets `require_serial: true`, so pre-commit passes the files of the hook to one invocation of ast-grep. The guard `timeout 10` stays: the limits of the stage `pre-push` add up to 119 s of the 120 s limit of the agent shell, and a longer guard fails the invariant test of that sum.
- A comment of the hook states why the hook runs one invocation.
- The change carries a spec delta, because a hook of `.pre-commit-config.yaml` is a manifest that a consumer observes: it is the definition that the check `Static Analysis` runs, and the capability `check-definitions` holds a requirement for each hook of that file (`openspec/specs/check-definitions/spec.md`).

## Capabilities
- **New Capabilities**: none.
- **Modified Capabilities**: `check-definitions` (delta at `specs/check-definitions/spec.md`) — two added requirements: the hook `ast-grep-scan` runs its files in one invocation under its `timeout` guard, and the check `Static Analysis` concludes `success` on `main`.

## Impact
- `.pre-commit-config.yaml`, hook `ast-grep-scan` (`.pre-commit-config.yaml:167-177`): one new key, `require_serial: true`.
- The hook, run over the 2971 files that its `files` pattern selects, takes 6.2 s instead of 12.4 s and no longer fails with exit code 124. `make lint` takes 79 s on the host of this plan with no network failure.
- Nothing under `src/`, no test and no workflow changes. The other 46 hooks of `.pre-commit-config.yaml` stay as they are.

## Fit
One pull request: one key and one comment in `.pre-commit-config.yaml`, and the two requirements of `check-definitions` that state the result.

## Feasibility
**Premise verdict:** holds

- The versions of this plan run are uv 0.13.15, pre-commit 4.7.0 and ast-grep 0.51.4, with pre-commit run as `uv run pre-commit`.
- `SKIP=openspec-validate,openspec-archived,vale-test make lint` on commit `244bf6338`, the tree of this plan, prints `ast-grep scan (rules in .ast-grep/rules).............................................Failed`, `- hook id: ast-grep-scan` and `- exit code: 124`, in 4 runs of 4.
- `uv run pre-commit run ast-grep-scan --all-files --hook-stage manual` prints `Failed` and `- exit code: 124`, in 3 runs of 3.
- The guard is `.pre-commit-config.yaml:173`: `entry: timeout 10 env UV_MALWARE_CHECK=0 uv run --no-sync ast-grep scan --error=unused-suppression --error=no-suppress-all`.
- pre-commit splits the files of a hook into batches and starts one process for each batch at the same time: `pre_commit/lang_base.py:156-170` sets `jobs = 1` for `require_serial: true` and `jobs = target_concurrency()` otherwise, `pre_commit/lang_base.py:135-143` reads that count from `os.sched_getaffinity(0)`, and `pre_commit/xargs.py:156-180` runs that many batches at once. On this host that count is 16 (`len(os.sched_getaffinity(0))`), the quota of the cgroup is 2 CPUs, and the hook receives the 2971 tracked Python and CSS files that its pattern selects, in 16 batches, 15 of 186 files and one of 181.
- The time of one batch alone is 0.4 s, 16 of them at the same time take 5.8 s to 12.4 s each. So the guard of 10 s ends a batch.
- With `require_serial: true` in a copy of the configuration, the same hook command exits 0 in 6.2 s, in 3 runs of 3, and the full `SKIP=openspec-validate,openspec-archived,vale-test make lint` prints `ast-grep scan (rules in .ast-grep/rules).............................................Passed`. The other failure of that run was `kubeconform`, which downloads its schemas from the network; the same hook passed in an earlier run of the same command on this host.
- The Security Scan step of the check, `uv run devops scan report --sarif .data/scan.sarif --skip bandit,trivy,kubelinter,kubeconform`, exits 0 on this tree.
- The issue names no step and no log line. The hook `ast-grep-scan` is the only failure of the `make lint` step on this tree that the network of this host does not cause.
- Not confirmed here: `make test-bwrap`, the next step of the check, does not run on this host. bwrap refuses a namespace (`bwrap: No permissions to create a new namespace`), so its 55 marked cases failed before any test body. The log of the failed run of `d680ad8` on GitHub is not readable in this environment.

## Existing Tool Considered
No new tool or library: pre-commit 4.7.0 holds the key `require_serial`, which 22 of the 47 hooks of `.pre-commit-config.yaml` already set, and it sets the number of file batches that run at once (`pre_commit/lang_base.py:156-170`). No internal code is deleted.
