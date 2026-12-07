# Proposal: #8938

## Why

CronWorkflow `infra-drift` (`k8s/devops/cronworkflow-infra-drift.yaml`) runs `devops infra drift --all` in a pod with no checkout of any `infra.repos` repository and exits non-zero whenever `resolve_target` finds a missing directory (`src/devops_cli/infra/onboard.py:119-121`). Additionally, `devops infra drift` exits `2` on drift unconditionally (`src/devops_cli/infra/drift.py:244`), causing known drift to fail Kubernetes Workflow runs even after recording telemetry and updating the marker issue.

## What Changes

- Extend `clone_argv` and `clone_repo` in `src/devops_cli/git/operations.py` with an optional keyword-only `depth: int | None = None` (`--depth <n>`).
- In `run_drift_all` (`src/devops_cli/infra/drift.py`), run each eligible repository inside `repo_scope(entry.repo)`: when its checkout directory does not exist (and not in `--dry-run`), shallow-clone `https://github.com/<owner>/<name>.git` (`depth=1`) via `clone_repo`; if cloning fails, record the repository name and git error, mark the run failed, and continue to remaining repositories.
- Add `--detailed-exitcode` to `devops infra drift` (`src/devops_cli/commands/infra.py`): exit `0` on drift unless `--detailed-exitcode` is passed (then exit `2`), keeping exit `1` for errors.
- Document `infra.repos` in the `Cluster overrides` row of `k8s/README.md`, document shallow cloning, `--detailed-exitcode`, and `devops-cli-config-overrides` in `docs/CLUSTER.md` ("Infra drift"), add help text in `src/devops_cli/lang/en/help.py`, and regenerate CLI reference docs via `uv run devops docs generate`.

## Capabilities

- `infra-drift`: Auto-clone missing `infra.repos` checkouts (`--depth 1`) in `devops infra drift --all`, continue across per-repo clone errors, and make exit code `2` opt-in via `--detailed-exitcode`.

## Impact

- Enables `cronwf/infra-drift` to check configured `infra.repos` without pre-baked clones in the runner pod and complete `Succeeded` when recording known drift.

## Feasibility

- Checked `src/devops_cli/infra/drift.py:198-289`, `src/devops_cli/infra/onboard.py:105-123`, `src/devops_cli/git/operations.py:248-260`, and `src/devops_cli/commands/infra.py:254-296`: all hooks and call sites match the proposal.
- Confirmed `repo_scope` (`src/devops_cli/telemetry/repo_context.py:27`) feeds `current_repo()` to `app_installation.py` and logging records.

## Existing Tool Considered

Reuses `clone_repo` (`src/devops_cli/git/operations.py`) and `repo_scope` inside `run_drift_all`, adopting OpenTofu's `-detailed-exitcode` convention (`src/devops_cli/tf/analysis.py:571`) instead of an Argo git input artifact or shell wrapper.
