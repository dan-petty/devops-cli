# Design

## Decisions

### Same option as the other Loki readers

`devops telemetry usage-errors` adds `--loki-url` (`src/devops_cli/commands/telemetry.py:554-557`) with the same help words as `devops roadmap eval funnel` (`src/devops_cli/commands/roadmap_eval_funnel.py:51-53`), so callers learn one option across Loki commands. The error text of `resolve_loki_url` (`src/devops_cli/k8s/logql.py:481-490`) stays unchanged because every command-line path that reaches it now provides `--loki-url`.

## Rejected alternatives

- Change `resolve_loki_url` (`src/devops_cli/k8s/logql.py:481-490`) to name `DEVOPS_CLI_LOKI_URL` (`docs/ENV_VARS.md:173`) instead of `--loki-url`. Rejected: the other Loki commands (`src/devops_cli/commands/roadmap_eval_funnel.py:52`, `src/devops_cli/commands/roadmap_eval_grades.py:81`, `src/devops_cli/commands/roadmap_step_grade_check.py:41`, `src/devops_cli/commands/roadmap_step_usage_errors.py:30`, and `src/devops_cli/commands/k8s/cluster_context.py:459`) accept `--loki-url`, and callers should not need an environment variable for a single call.
