# Proposal: #8419

## Why

Issue #8419: the job `fail-to-pass` of `.github/workflows/fail-to-pass.yml` runs on a stock runner that holds no `promtool`, so each test that carries `@pytest.mark.live("promtool")` skips there. The replay records such a test as `skipped on base`, and a fix whose only proof is a promtool rule case fails `Fail-to-Pass Check` with "A fix needs at least one changed test that fails on base" (#8405, #8414). The absence of a tool rejects the fix, and not the work of the fix.

## What Changes

- The job `fail-to-pass` of `.github/workflows/fail-to-pass.yml` gains two steps between `Set up uv toolchain` and `Replay changed tests against base`:
  - `Copy promtool from the devtools image`: `./.github/actions/devtools-commands` with `commands: promtool`.
  - `Put promtool on PATH`: `echo "$BIN_DIR" >> "$GITHUB_PATH"`, with `BIN_DIR` set from the `path` output of the step above.
- Both steps are the two steps that the shard job of `.github/workflows/ci.yml` runs for promtool (#2472). The job names no version and adds no download: the action restores the binary from the cache of the pinned devtools image, and builds the stage only on a miss.
- The job keeps its `paths` filter (`src/**/*.py`) and its `if` (a title that starts with `fix(`): both already match the pull request of a fix whose proof is a promtool case. No other file of the repository changes.
- One spec delta, in the existing capability `ci-fail-to-pass`: it adds the requirement that the job that runs the check holds `promtool` on `PATH`. The change alters a behavior that a consumer observes, because the outcome of the check changes: a changed promtool case runs on the runner and counts as the proof of a fix, where it skips and counts as none now. The rules of `devops test fail-to-pass` itself stay as they are, so no existing requirement is modified.
- No document changes. `docs/SDLC.md:225` states the rule that a job on the runner host copies the commands that it names with `.github/actions/devtools-commands` and puts their directory on `PATH`; this change follows that rule and changes no text of it. No document names the tools of the job `fail-to-pass`, and `docs/CLUSTER.md:191` and `tests/support/promtool.py:3` already name the action as the source of promtool.
- The change fits one pull request.

## Capabilities

### New Capabilities

None. The change adds no capability.

### Modified Capabilities

- `ci-fail-to-pass`: the job `fail-to-pass`, which runs the check, gains the requirement that it holds `promtool` on `PATH`. The requirement is added; no requirement of the capability changes.

## Impact

- After the merge, a fix pull request whose only proof is a changed promtool rule case passes `Fail-to-Pass Check`: the replay runs the case on base and on the head instead of skipping it.
- Each run of the job adds one step that restores the binary from the cache of the devtools image. The cache key holds the runner, the digest of the image and the sorted command names (`.github/actions/devtools-commands/action.yml:28-42`), so this job shares the entry that the six shards of `Tests & Coverage` already save: both name `promtool` alone. On a miss, the action builds the `devtools-bin` stage and pulls the image; #6416 measured 35 s to 61 s for that step.
- The job limit of `timeout-minutes: 20` stays: the added step is under a minute on a cache hit, and the replay of the changed test files keeps its present share of the limit. `tests/invariants/test_workflow_contracts.py:38` needs each new step limit to stay under the limit of its job, so neither new step sets one.
- No required check and no repository setting changes. The job stays no required check of `main` (ADR 0043).

## Feasibility

Read on 2026-12-05 against `origin/main` at `518663f7e` with `promtool 3.16.0` on the host, and `openspec 2.3.0`.

- `.github/workflows/fail-to-pass.yml:48-65` holds the three steps of the job `fail-to-pass`: the checkout, `Set up uv toolchain` and `Replay changed tests against base`. No step copies a tool, and `grep -n promtool .github/workflows/fail-to-pass.yml` prints no line.
- The test carries the mark: `tests/prometheus/test_k8s_monitoring_alerting.py:477` is `@pytest.mark.live("promtool")`. The root conftest skips a live test whose binary is absent with `f"{missing} is not installed"` (`tests/conftest.py:1447-1450`), and the report line of the replay is `{status} on base: {test_id}{detail}` (`src/devops_cli/lang/en/messages.py:2567`), which is the log line of the issue.
- The binary is the only reason for the skip. Without it, `env PATH=/usr/bin:/bin .venv/bin/python -m pytest tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts -n 0 -rs` prints `SKIPPED [1] tests/prometheus/test_k8s_monitoring_alerting.py:477: promtool is not installed`. With `promtool 3.16.0` on `PATH`, `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts` prints `1 passed in 107.90s`.
- The job that holds the binary does it with the two steps that this change copies: `.github/workflows/ci.yml:222-231` (`.github/actions/devtools-commands` with `commands: promtool`, then `echo "$BIN_DIR" >> "$GITHUB_PATH"`).
- The filter and the condition already admit such a fix. `.github/workflows/fail-to-pass.yml:15-17` lists `src/**/*.py`, which matches the docstring change of #8414 under `src/devops_cli/telemetry/sigterm_export.py`, and `:41-44` accepts a title that starts with `fix(`.
- The set that the issue names is the six test functions that carry the mark: `grep -rn '^@pytest.mark.live("promtool")' tests/` prints 6 lines, in `tests/prometheus/test_k8s_monitoring_alerting.py:477`, `tests/prometheus/test_dashboard_queries.py:197` and `tests/roadmap/project_review/test_review_catalog.py:471,532,586,650`. One binary satisfies all six, because each names the same command, so none of the six is left out. This change claims nothing about the result of each of them on the runner: it removes the skip that their absent binary caused.

## Existing Tool Considered

`promtool` of the devtools image covers the need. The image installs it (README.md, "One Source of Tools"), the action `.github/actions/devtools-commands` copies a single-file command of that image with no version of its own, and the shard job of `ci.yml` already takes promtool this way (#2472, #6416). The change builds nothing: two steps of ten lines, and no code of `src/`. It deletes no internal code, because the repository holds no code of the tool. The alternatives check of the issue body gives the verdict `in-use` for `promtool` (Apache-2.0, maintained), and it lists no lack.
