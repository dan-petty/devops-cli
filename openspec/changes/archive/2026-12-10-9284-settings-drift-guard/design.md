# Design

## Decisions

### A command resolves the drift stacks and fails on none

`drift_stacks(settings)` in `src/devops_cli/tf/access.py` returns one `{repo, path}` item for each `tf.stacks` entry that has a `repo` and a `path` that starts with `tf/github/` in its normal form. `normalize_stack_path` in the same module gives the normal form, and `TFConfig` uses it to compare stack paths. Thus `./tf/github/x/` gives the item path `tf/github/x`. `plan-stack` joins the path to the root of the clone of `repo`, so the path is relative to that root. The inline Python of `resolve-stacks` compared the raw path, so it left out a spelling such as `./tf/github/x` that `TFConfig` accepts. When no entry qualifies, the function raises `ConfigurationError` with `key="tf.stacks"`. Its message is `ERRORS.tf.drift_stacks_none`: it names `tf.stacks`, gives the form of an entry and names `spec.suspend` of the CronWorkflow for an environment with no GitHub root.

`devops tf drift-stacks` calls the function. With `--json` or `--format json` it writes the list to standard output, which Argo Workflows reads as the step result. With the default table format it prints a table for a person. The command reads only the configuration, so its dry run class is `no-external-request`. The project error seam prints a raised `DevOpsCLIError` and exits with its exit code 1, so the command adds no error path of its own.

Step `resolve-stacks` runs `devops tf drift-stacks --json`. A failed step ends the Workflow Failed, so the existing `GitHubSettingsDriftFailed` rule and its promtool cases cover the zero-stack run with no change.

### The clone token needs a test and no code

`plan-stack` clones the stack repository with `clone_repo`. The process runner pins the installation token of the Service App on each git child of a process that acts as the App (`_github_pin`, `src/devops_cli/core/process.py:705`). The new test in `tests/git/test_git_operations.py`, the mirror of `clone_repo`, sets the App configuration and private key, routes the token mint in the GitHub API fake, and answers the git child through `faked_children`. Thus the real process runner and its pin run. The test proves that the token is in `GH_TOKEN` and in no other variable of the child environment. `ProcessFake` replaces the runner, so a test with it cannot see the pin.

### A podman run replaces the live zero-stack check

The refine block of #9284 asks that the next 06:15 UTC run ends Failed when the live `tf.stacks` has no GitHub stack. That check cannot run: the homelab entry is live (dan-petty/homelab#1242), and an agent must not change a live object that git owns. Thus the follow-up runs `devops tf drift-stacks --json` in the released runner image with an empty configuration, and the existing promtool cases of `GitHubSettingsDriftFailed` prove that a Failed run fires the alert. These two checks together prove the scenario "The live run resolves no stack" of `github-settings-drift`.

## Rejected alternatives

- Keep the zero-stack run Succeeded and send the count of resolved stacks as a metric with an alert on 0. Rejected: it needs a metric path from a short Workflow pod, a new rule and new promtool cases, for the same signal that a Failed run gives through the existing rule at `k8s/devops/monitoring/prometheus-rules-values.yaml:687-694`.
- Add a config key, such as `tf.drift_requires_stacks`, that only some environments set. Rejected: a new environment with an empty list passes silently again, so the defect class stays. `run_drift_all` fails on an empty `infra.repos` with no such key (`src/devops_cli/infra/drift.py:298-299`).
- Fail in the manifest with an Argo Workflows `when:` step or an expression on the result. Rejected: the Argo Workflows `withParam` of an empty list expands to zero steps and the Workflow ends Succeeded (live run `github-settings-drift-1796796900`), and a manifest expression has no test of project source code.
- Use `is_github_stack_path` (`src/devops_cli/tf/access.py:47`) as the filter. Rejected: it also accepts a path with `tf/github` deeper in the tree, such as `/home/user/tf/github/x`, and `plan-stack` joins the path to the root of the clone. The spec takes a path that starts with `tf/github/` from the root of the clone.
- Add token code to `clone_repo` or to the manifest, such as a `GH_TOKEN` env entry or a token in the clone URL. Rejected: the process runner already gives the git child the installation token (`src/devops_cli/core/process.py:705`, line 1367), and the live run `github-settings-drift-vhhdp` cloned private `dan-petty/homelab`. A token in the URL would also put it in the argv.
