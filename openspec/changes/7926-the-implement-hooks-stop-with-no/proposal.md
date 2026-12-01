# Proposal

## Why

The implement job of #7926 stops at the hooks step with class `ci_infra` for a repository that has `pyproject.toml` and `.pre-commit-config.yaml` but no `uv.lock`, because `--frozen` needs the lock file. A person must not have to commit a lock file and a dev group into each managed repository.

## What Changes

- Add the constant `CONST_PRE_COMMIT_TOOL_VERSION` with the value `4.7.0` and the helper `has_uv_lock`, and give `pre_commit_command` a `locked` option, in `src/devops_cli/roadmap/implement/implement_hooks.py:def pre_commit_command`.
- Build the command as `uv tool run --from pre-commit==4.7.0 pre-commit <args> --config <config>` when the checkout holds no `uv.lock`. Keep `uv run --frozen pre-commit` when it holds one.
- Pass the lock state of the checkout from `src/devops_cli/roadmap/implement/implement_run.py` to `src/devops_cli/roadmap/implement/implement_scoped_ci.py:def scoped_checks`, so the pre-push check uses the same command.
- Update the existing tests whose checkouts hold no `uv.lock`: they expect the `uv tool run` command, and the tests of a locked world keep the `uv run --frozen` command.
- Change the requirement `The hook commands of a Job lock nothing` of `roadmap-implement-runner`: it names both commands, with scenarios for a locked and an unlocked checkout.
- Leave `bootstrap_checkout` as it is: the isolated tool environment needs no `uv sync`, so a checkout with no lock file gets no command there.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-runner`: The hook commands of a Job lock nothing

## Impact

- Code: `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/implement/implement_hooks.py`, `src/devops_cli/roadmap/implement/implement_scoped_ci.py`, `src/devops_cli/roadmap/implement/implement_run.py`
- Tests: `tests/roadmap/implement/test_roadmap_implement_hooks.py`, `tests/roadmap/implement/test_roadmap_implement_scoped_ci.py`, `tests/roadmap/implement/test_roadmap_implement_step_hooks.py`, `tests/roadmap/implement/test_roadmap_implement_step_repair.py`, `tests/roadmap/implement/test_roadmap_implement_job_hooks.py`, `tests/roadmap/implement/test_roadmap_implement_project_steps.py`, `tests/roadmap/implement/test_roadmap_implement_phase_marks.py`, `tests/roadmap/implement/test_roadmap_implement_job_scoped.py`, `tests/telemetry/test_roadmap_intake_implement_metrics.py`

## Feasibility

- Premise confirmed with `read_file` on `src/devops_cli/roadmap/implement/implement_hooks.py`: src/devops_cli/roadmap/implement/implement_hooks.py:156:`return [BIN_UV, "run", "--frozen", BIN_PRE_COMMIT, *args, "--config", str(config)]`. The function is src/devops_cli/roadmap/implement/implement_hooks.py:def pre_commit_command.
- Premise confirmed with `read_file` on `src/devops_cli/roadmap/runner_tools.py`: src/devops_cli/roadmap/runner_tools.py:427:`if (checkout / _UV_LOCK).is_file():`. The sync runs only inside that branch, so a checkout with no lock gets no command (src/devops_cli/roadmap/runner_tools.py:def bootstrap_checkout).
- Probe lines that confirm the files exist: "The path `tests/roadmap/implement/test_roadmap_implement_hooks.py` is a file of the staging commit." The hooks module calls the builder at src/devops_cli/roadmap/implement/implement_hooks.py:162:`command = pre_commit_command(config, *args)`.
- `search_code` for `run --frozen pre-commit` in `tests` listed these files that expect the frozen command: `tests/roadmap/implement/test_roadmap_implement_hooks.py`, `tests/roadmap/implement/test_roadmap_implement_job_hooks.py`, `tests/roadmap/implement/test_roadmap_implement_job_scoped.py`, `tests/roadmap/implement/test_roadmap_implement_phase_marks.py`, `tests/roadmap/implement/test_roadmap_implement_project_steps.py`, `tests/roadmap/implement/test_roadmap_implement_scoped_ci.py`, `tests/roadmap/implement/test_roadmap_implement_step_hooks.py`, `tests/roadmap/implement/test_roadmap_implement_step_repair.py` and `tests/telemetry/test_roadmap_intake_implement_metrics.py`. That is 9 files. Each group lists its files.
- `make_checkout` in `tests/support/implement_step.py` commits no `uv.lock`, and `job_world` holds none. Only `locked_world` in `tests/roadmap/implement/test_roadmap_implement_job_scoped.py` adds one. So the plan updates those tests to expect `uv tool run --from pre-commit==4.7.0 pre-commit`. It does not add a lock to the shared fixture, because `make_checkout` serves many other tests that read its file list.
- The first check of the last group runs `uv run devops ci test tests/roadmap/implement tests/roadmap/steps tests/telemetry/test_roadmap_intake_implement_metrics.py`. A test that this run shows red and no group names is a gap that the group fixes before it ends.
- The pin comes from `pyproject.toml`: `"pre-commit==4.7.0",` in the `dev` group. The plan adds the new constant `CONST_PRE_COMMIT_TOOL_VERSION`, because the staged tree defines no constant for this version. It relies on no existing constant value.
- Issue #7924 is a premise of the issue text. Its state is not checked in this run.
- Preconditions of the calls: `has_uv_lock` needs a checkout of the repository (a path). `run_subprocess` in `_pre_commit` needs a checkout and a network, because `uv tool run` fetches pre-commit from the public package index. The tests double only the process edge, so they need no network.
- Program `uv` is in the runner image tools list (`Runner tools: uv, ...`), so it is not `NOT_IN_RUNNER`. No new program enters the image. `uv tool run` writes its isolated environment to the uv cache. The pod has `readOnlyRootFilesystem: true`, and this is not checked against a real runner. A failed fetch exits non-zero and the install stops with class `ci_infra`, as before.
- First check against the real system: `uv run devops ci test tests/roadmap/implement/test_roadmap_implement_hooks.py`, then `uv tool run --from pre-commit==4.7.0 pre-commit --version` in an empty directory in the runner image.
- No `rejected_plan` is in the input, so no earlier reason applies. The last `problem` asked to name the test functions of the two test-only groups. The new plan names them in code spans.
- The overlap #7929 changes `src/devops_cli/roadmap/runner_tools.py`, which holds src/devops_cli/roadmap/runner_tools.py:427:`if (checkout / _UV_LOCK).is_file():`. This plan does not change that module, so the two plans do not collide on a file.

## Existing Tool Considered

uv (https://github.com/astral-sh/uv), already in use: `uv tool run --from pre-commit==4.7.0` runs pre-commit in an isolated environment and reads no project lock file. The change adds only the choice of command in the hooks step. It builds no new tool.

## Dependencies

- #7929: the open pull request changes `src/devops_cli/roadmap/runner_tools.py`, which this plan does not change, so no file collides.
