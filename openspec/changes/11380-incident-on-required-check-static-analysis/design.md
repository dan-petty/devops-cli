# Design

## Context

See `proposal.md` for the failure. The pieces that the repair touches, read on commit `244bf6338`:

- The job `static` of `.github/workflows/ci.yml` is the required check `Static Analysis` (`:43-44`). Its step `Static checks (pre-commit, stage manual)` runs `SKIP=openspec-validate,openspec-archived,vale-test make lint` (`:116`), which is `uv run pre-commit run --all-files --hook-stage manual` (`Makefile:18-20`).
- The hook `ast-grep-scan` of `.pre-commit-config.yaml` (`:167-177`) holds `entry: timeout 10 env UV_MALWARE_CHECK=0 uv run --no-sync ast-grep scan --error=unused-suppression --error=no-suppress-all` (`:173`), `files: ^(src|tests|docs/assets/css/site|web/src)/` (`:175`), `types_or: [python, css]` (`:176`) and `stages: [pre-commit, pre-push, manual]` (`:177`). It sets no `require_serial`.
- pre-commit 4.7.0 gives the files of a hook to the language backend (`pre_commit/commands/run.py:190-201`). `pre_commit/lang_base.py:156-170` then sets `jobs = 1` when the hook holds `require_serial: true` and `jobs = target_concurrency()` otherwise; `target_concurrency()` reads `xargs.cpu_count()`, which is `len(os.sched_getaffinity(0))` (`pre_commit/lang_base.py:135-143`, `pre_commit/xargs.py:26-34`). `pre_commit/xargs.py:156-180` splits the file list into that many or more partitions and runs `min(len(partitions), target_concurrency)` of them at once, and each partition starts the tool again, with its rule set.
- Hooks run one after another (`pre_commit/commands/run.py:282-299`), so the contention is between the partitions of this one hook.
- The file list of the hook on this tree is 2971 files (2971 tracked Python and CSS files under the four paths, counted with `git ls-files`), which pre-commit splits into 16 partitions, 15 of 186 files and one of 181, on a host whose `sched_getaffinity` reports 16 CPUs.

## Goals / Non-Goals

**Goals:**

- `uv run pre-commit run ast-grep-scan --all-files --hook-stage manual` exits 0 with no `exit code: 124` on a host with fewer CPUs than its affinity set reports.
- The `make lint` step of `Static Analysis` passes.
- The guard of the hook and the sum of the limits of the stage `pre-push` stay as they are.

**Non-Goals:**

- No change to the rules of `.ast-grep/`, to the `files` pattern of the hook or to ast-grep itself.
- No change to another hook, to `ci.yml`, to the Makefile or to a document.
- No new test: the scenario of a hook of `.pre-commit-config.yaml` has its validator command as its proof, not a pytest test.

## Decisions

### Set `require_serial: true` on the hook `ast-grep-scan`

pre-commit then gives `jobs = 1` to `xargs` (`pre_commit/lang_base.py:157-158`), which puts all 2971 files in one partition (`pre_commit/xargs.py:86` makes `max_args` the whole list) and starts ast-grep once. Measured on this host (2 CPUs of quota, affinity 16):

| run | wall | result |
| --- | --- | --- |
| 16 invocations at once, one for each partition of 186 files | 12.4 s, 5.8 s to 12.4 s each | 16 of 16 over the 0.4 s that one partition alone takes |
| the same 186 files alone | 0.4 s | - |
| the hook with `require_serial: true` | 6.2 s | exit 0, 3 runs of 3 |
| the hook as it is | 10.6 s | exit 124, 3 runs of 3 |

The whole scan costs about 6 CPU-s, so the guard of 10 s ends a partition only because 16 of them fight for 2 CPUs. `require_serial: true` removes the fight and the scan also gets faster: one invocation of 5.9 s to 6.4 s against 12.4 s of wall with the partitions at the same time.

### Keep `timeout 10`

`tests/invariants/test_workflow_contracts.py:321-335` sums the `timeout` limits of the hooks of the stage `pre-push`, adds the 25 s of the push outside the hooks and refuses 120 s or more. The limits of today are 4 (`ruff-check`), 6 (`ruff-format`), 10 (`ast-grep-scan`), 24 (`branch-current`), 10 (`deptry`), 8 (`uv-lock-check`), 5 (`argo-lint`), 8 (`actionlint`), 10 (`zizmor`), 3 (`image-scan-paths`) and 6 (`commitizen-branch`), which is 94 s, and 94 + 25 = 119 s. A guard of 20 s or more on `ast-grep-scan` makes the sum 129 s and the test fails. The measured time of the hook with one invocation is 6.2 s of that 10 s guard.

### Change nothing else

The census of the hooks of `.pre-commit-config.yaml` on this tree, with a probe over the parsed YAML: 47 hooks in 7 repositories, 12 of them hold a `timeout` in the entry or in the args, 9 of those 12 set `require_serial: true`, and 9 of the 12 set `pass_filenames: false`, which makes pre-commit start the tool once. Exactly one of the 47 hooks both receives filenames and sets no `require_serial: true`: `ast-grep-scan`. So this change repairs the one hook with the defect, and no other hook needs a change now.

No document states the concurrency of the hook. `docs/SDLC.md:205` says that each hook of the stage `pre-push` runs under coreutils `timeout` of 4 s to 10 s, and `docs/SDLC.md:217` lists `ast-grep-scan` over the same four paths; both stay true. The comment of the hook (`:169-172`) gains one sentence in ASD-STE100 that names the cause and the measured times.

## Rejected alternatives

- **Raise the guard to `timeout 30` and keep the concurrent partitions.** Rejected: `tests/invariants/test_workflow_contracts.py:333-335` sums the limits of the stage `pre-push`; the probe over a copy of `.pre-commit-config.yaml` with `timeout 30` on `ast-grep-scan` gives 139 s against the 120 s limit, so `test_the_pre_push_hooks_end_before_the_agent_shell_limit` fails. The partitions would also still fight for the CPUs: 16 of them took 5.8 s to 12.4 s each for 6.7 s of work.
- **`pass_filenames: false`, one scan of the whole tree.** Rejected: the hook runs on the stages `pre-commit` and `pre-push` too (`:177`), where it scans only the files of the commit or of the push. With `pass_filenames: false`, each commit scans all 2971 files, measured 5.9 s, and the scope of the check is lost.
- **Narrow `files` to `src/`.** Rejected: 3 of the 30 rules of `.ast-grep/rules` name `tests/**` as their files (`test-elapsed-upper-bound.yml`, `test-function-has-assertion.yml`, `test-pytest-raises-checks-error.yml`). The 1805 test files take 3.3 s of the 5.9 s, so narrowing would help the time, but it stops those three checks.
- **Set `PRE_COMMIT_NO_CONCURRENCY` in the hook entry.** Rejected: pre-commit reads that variable from the environment of the pre-commit process (`pre_commit/lang_base.py:136-137`), not from the entry of the hook, and the variable would affect every hook of the run. `require_serial: true` is the key that the file already uses for 22 hooks.

## Risks / Trade-offs

- [The hook takes 6.2 s of its 10 s guard on this host, so a much slower runner could still reach the guard.] → The scan is one process over 2971 files and the runner of `Static Analysis` gives the step 5 minutes (`timeout-minutes: 5`, `.github/workflows/ci.yml:112-114`); the hook was at 60 % of the guard here and the guard cannot be raised without failing the invariant test of the push limits. If the tree grows past the guard, the follow-up is to narrow the `files` pattern or to move the three rules of `tests/**` to their own hook.
- [The hook no longer splits a large file list into several processes, so one slow rule stops the whole scan.] → This is the same guard it had before, and a failure names the hook (`ast-grep scan (rules in .ast-grep/rules)`).

## Open Questions

- The issue names no failing step and the log of the failed run of `d680ad8` is not readable in this environment. `make lint` fails on this tree in the hook `ast-grep-scan` with exit code 124, and that is the only failure of the step that is not a network failure of the host. If the log of the run shows another step, that step needs its own item.
- `make test-bwrap`, the next step of the check, does not run on the host of this plan (bwrap refuses a namespace), so this plan does not confirm it. The job runs it on the runner of GitHub, where the host can make the sandbox.
