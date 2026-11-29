# Design

## Decisions

- **Remove checkout inspection completely from `resolve_environment` and `EnvironmentTree`**: `resolve_environment` returns `trees[0]` directly without invoking `git` or inspecting working tree status, restoring `EnvironmentTree` to `(root, repo)` and removing the `write` keyword argument from `resolve_environment`, `load_cluster_secrets_table`, and all command callers.

## Rejected alternatives

- **Emit warnings only and drop `ConfigurationError` in `src/devops_cli/k8s/environment.py:303`**: Rejected because inspecting every `infra.repos` checkout still runs four `git` subprocesses on every environment lookup and emits stderr warnings for normal untracked or unpulled files.
- **Remove `write=True` only in `src/devops_cli/commands/k8s/cluster_secret_push.py:227`**: Rejected because `deploy-stack`, `teardown-stack`, `bootstrap`, `ollama prune`, `bootstrap-mattermost`, `bootstrap-gitops`, and `grafana dashboards sync` resolve the same `infra.repos` checkout and hit the same refusal when a local checkout has untracked or unpulled state.
