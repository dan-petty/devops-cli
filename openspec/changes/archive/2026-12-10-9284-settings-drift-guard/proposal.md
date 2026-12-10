# Proposal: #9284

## Why

The CronWorkflow `devops/github-settings-drift` reports Succeeded when it plans no OpenTofu stack (#9284). Step `resolve-stacks` of `k8s/devops/workflowtemplate-github-settings-drift.yaml` runs `devops config get tf.stacks --json` and filters the list with inline Python (lines 64-69). When no entry has a `repo` and a `tf/github/` path, the filter prints `[]` and exits 0. The `withParam` fan-out then skips `plan-stack`, and the Workflow ends Succeeded. The alert `GitHubSettingsDriftFailed` reads only the phase `Failed`, so it cannot fire. Thus a change of a repository setting outside OpenTofu stays unseen.

Two documents are also wrong. `openspec/specs/github-settings-drift/spec.md` does not say what a run with no GitHub stack does. `openspec/specs/tf-github-agent-guard/spec.md:31` says that `tf/github/dan-petty` is in `dan-petty/infra`. ADR 0063 moved the root to `dan-petty/homelab`, and `CONST_TF_CONVERGE_ROOTS` maps it there.

## What Changes

- New command `devops tf drift-stacks`. It reads `tf.stacks` and prints the `repo` and the `path` of each entry that has a `repo` and a path under `tf/github/`, in the normal form of the path. With `--json` it prints a JSON list. When no entry qualifies, it exits 1 with a message that names `tf.stacks`, and it prints nothing on standard output.
- Step `resolve-stacks` of WorkflowTemplate `github-settings-drift` runs `devops tf drift-stacks --json` in place of the inline Python filter. Thus a run with no GitHub stack ends Failed, and `GitHubSettingsDriftFailed` fires with no change to the rule or its promtool cases.
- A test proves that the clone of the stack repository in `plan-stack` gives git the installation token of the Service App only through `GH_TOKEN`, and that the token is not in the clone URL, the argv or the log. The process runner already does this (`_github_pin`, `src/devops_cli/core/process.py:705`, called at line 1367). The change adds no token code.
- The row of `GitHubSettingsDriftFailed` in `k8s/README.md` says that the alert also fires for a run that resolves no stack.
- The change alters a command, a message and a manifest, which a consumer observes. Thus it carries spec deltas.

## Capabilities

- `github-settings-drift`: ADDED requirements for `devops tf drift-stacks` and for the Failed run with no GitHub stack. MODIFIED requirement of the WorkflowTemplate: the resolver is `devops tf drift-stacks --json`.
- `tf-github-agent-guard`: MODIFIED requirements of the converge checks and of the converge move: `tf/github/dan-petty` is in `dan-petty/homelab`.

## Impact

- `src/devops_cli/tf/access.py`, `src/devops_cli/commands/tf.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/errors.py`, `src/devops_cli/lang/en/messages.py`.
- `k8s/devops/workflowtemplate-github-settings-drift.yaml`, `k8s/README.md`.
- Tests: `tests/commands/test_tf.py`, `tests/git/test_git_operations.py`, `tests/k8s/test_github_settings_drift.py`.
- Generated documents: `docs/CLI_REFERENCE.md`, `docs/commands/tf.md`.
- An environment with no GitHub root gets a Failed run each night until it adds a `tf.stacks` entry or sets `spec.suspend: true` on the CronWorkflow in its own overlay. The homelab entry `{path: tf/github/dan-petty, repo: dan-petty/homelab}` is live (dan-petty/homelab#1242).
- The change fits one pull request.

## Feasibility

- origin/main fb1842c8c: `k8s/devops/workflowtemplate-github-settings-drift.yaml:64-69` is the inline filter, and line 52 is the `withParam` fan-out over its output.
- Live run `github-settings-drift-1796796900` (2026-12-09 06:15 UTC): node `resolve` Succeeded with the result `[]`, node `plan-stack` Skipped, Workflow Succeeded in 10 s.
- `src/devops_cli/infra/drift.py:298-299`: `run_drift_all` returns exit 1 when no `infra.repos` entry is eligible. The new command follows the same rule.
- The clone token: `clone_repo` (`src/devops_cli/git/operations.py:254-260`) runs git through `run_subprocess`. `_github_pin` gives a git child of a process that acts as the GitHub App the minted installation token as `GH_TOKEN`. The runner image sets `gh auth git-credential` as the system credential helper (`Dockerfile:117`), which reads `GH_TOKEN`. The live run `github-settings-drift-vhhdp` (2026-12-10 08:42 UTC) cloned private `dan-petty/homelab` and stopped later at `tofu init`, which #9323 fixed. Thus the second gap of the issue does not occur, and the change adds no token code.

## Existing Tool Considered

Alternatives check verdict: `partly` (issue body). GitHub CLI's `gh auth git-credential` covers the clone authentication. The runner image already sets it, and the process runner already gives it the token, so the change uses it as it is. No open tool covers the typed `tf.stacks` resolution. Argo Workflows has no field that fails a step on an empty `withParam` list. `jq` can filter JSON, but it cannot read `TFConfig` or give the project's exit code and message. Build cost: about 3,000 tokens to build and 1,000 tokens to keep and fix, under 1 hour elapsed.

Internal code that the change deletes: the inline Python filter of step `resolve-stacks` (`k8s/devops/workflowtemplate-github-settings-drift.yaml:65-69`) and the assertion of `tests/k8s/test_github_settings_drift.py` that holds its command text.
