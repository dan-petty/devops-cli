# Proposal: #8041

## Why

Three places defined the checks of this repository in different ways: the hooks of `.pre-commit-config.yaml`, the rows of `devops ci`, and the jobs of `ci.yml`. A local result and a CI result could differ. Many rows ran custom Python from `tests/gate/` (9,230 lines in 15 modules) that is brittle and works only in this repository. The `openspec-gate` hook ran `timeout 90 uv run devops ci --only openspec` and failed with exit 124 on a loaded host, 3 commits of #8045 (#7928). The owner decided on 2026-12-01: pre-commit holds each static check, make targets run the tests and the builds, CI runs the same hooks and targets, and a custom check stays only where a standard tool expresses it.

## What Changes

- `.pre-commit-config.yaml` is the one definition of each static check. The three hooks that called `devops ci` go. New hooks call their tool directly: `openspec-validate` and `openspec-archived` (`openspec validate`, under a second), `mypy`, `deptry`, `uv-lock-check`, `uv-check`, `uv-audit`, `osv-scanner`, `bandit-src`, `bandit-tests`, `actionlint`, `zizmor`, `docs-check`, `devcontainer-validate`, `kube-linter`, `kubeconform`. `ruff-check`, `ruff-format`, `ast-grep-scan`, `hadolint` and `rumdl-check` also run in the stage `pre-push` or `manual`. The stage `manual` is the run of CI. Each `pre-push` hook runs under `timeout`, and the limits stay under the 120 s of the agent shell.
- The Makefile holds `install`, `lint`, `test`, `test-bwrap` and `build`. `make test SHARD=<k> SHARDS=<n>` runs one shard of the suite.
- `ci.yml` runs `make lint`, `make test-bwrap`, `make test` and a shuffled `pytest` run in place of the rows of `devops ci`.
- `tests/gate/` and every test of it go. The pull request lists each dropped rule.
- Two checks become plain pytest tests: the git transcripts (`tests/core/test_git_recording.py`) and the test settings (`tests/invariants/test_test_settings.py`). The Ruff caps keep a test (`tests/commands/test_ruff_complexity_cap.py`).
- The rows of `devops ci` that ran a gate module go, and so does the gate replay of `devops ci fail-to-pass`. The command and its other rows stay until #8042 deletes it.

## Capabilities

### New Capabilities

- `check-definitions`: the one definition of each static check, the make targets, and the CI jobs that run them.

### Modified Capabilities

- `ci-gate-rows`, `ci-fail-to-pass`, `invariant-test-execution`, `rumdl-link-check`, `test-ratchets`, `gateway-caller-telemetry`, `k8s-network-policies`, `product-monitoring-content`, `argo-workflow-templates`, `docs-code-span-paths`, `k8s-job-policy-sizelimit`, `roadmap-eval-implement`, `roadmap-fix-checks`, `roadmap-implement-runner`, `roadmap-stage-eval`, `uv-malware-check`: the requirements of the deleted gate checks go, and remaining hook and workflow references match the pre-commit and Makefile layout.

## Impact

- A commit that changes `openspec/` runs `openspec validate` in under a second, and no hook calls `devops ci`.
- CI shows the hooks and the make targets in its logs. The jobs `Static Analysis` and `Tests & Coverage` keep their names, which the `main` ruleset reads.
- Rules that no standard tool expresses stop: see `design.md`, "Dropped rules".
- `devops ci job-time`, `devops ci durations`, `devops ci fail-to-pass` and `devops ci test` stay for #8042. They read GitHub state or run a plain test selection, and they have no hook form.

## Feasibility

- `openspec validate --all --strict` takes 0.7 s and `--archived` 1.7 s on this tree (2,124 archived changes). The 90 s of the old hook was the start of `uv run devops ci` and its gate.
- `pre-commit run --all-files --hook-stage manual` ran every hook of the new set on the tree.
- `pytest --collect-only` of the whole suite takes 57 s on one worker (28,900 tests). A splitter that runs after collection, such as `pytest-split`, makes each xdist worker pay it, so it breaks rule 5 (#2371). `make test` keeps the shard list of `devops_cli.core.test_selection` (`python -m devops_cli.core.test_shards`).

## Existing Tool Considered

pre-commit runs each hook, and `make` runs the targets. ruff, mypy, deptry, bandit, actionlint, zizmor, kube-linter, kubeconform, osv-scanner, hadolint, rumdl and `openspec validate` replace the rows that wrapped them. pytest-randomly shuffles the changed tests. `pytest-split` was rejected for the shards (see Feasibility). Cost of the custom code that stays: `shard_test_files` and a 15-line module that prints its list.
