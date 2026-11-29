# Proposal: #7316

## Why
`devops k8s deploy-stack` and `devops k8s teardown-stack` validate required paths in the environment tree and the presence of Argo CD Applications, yet never check the Helm `valueFiles` named by Application chart sources. Dry runs and pre-cluster validation pass even when an in-tree values file is missing.

## What Changes
- Add `SourceTrees.origin_value_file` in `src/devops_cli/k8s/app_sources.py` to resolve plain or origin `$<ref>/<path>` values paths offline without fetching other repositories.
- Add `EnvironmentTree.require_value_files(trees)` in `src/devops_cli/k8s/environment.py` to scan Application chart sources, skip files outside `EnvironmentTree.root` or on non-origin refs, and raise `ConfigurationError` naming every missing in-tree values file.
- Call `env.require_value_files(trees)` in both `deploy_stack` and `teardown_stack` (`src/devops_cli/commands/k8s/stack_lifecycle.py`) before collecting targets or invoking kubectl or helm.

## Capabilities
- `k8s-helm-deploy`: Refuse environment trees missing in-tree Application Helm `valueFiles` in both `deploy-stack` and `teardown-stack` before cluster or Helm commands run.

## Impact
- `src/devops_cli/k8s/app_sources.py`
- `src/devops_cli/k8s/environment.py`
- `src/devops_cli/commands/k8s/stack_lifecycle.py`
- `src/devops_cli/lang/en/errors.py`
- `tests/k8s/test_environment.py`
- `tests/commands/k8s/test_k8s.py`

## Feasibility
`chart_sources` already parses `helm.valueFiles` and `$ref` sources across `EnvironmentTree.application_dirs`, and `_source_trees` provides the origin checkout and normalized origin URL.

## Existing Tool Considered
Helm and Argo CD only fail at render or sync time inside cluster/Helm runs and do not validate `helm.valueFiles` offline before `deploy-stack` or `teardown-stack`. Keeping the offline check in `EnvironmentTree` avoids external dependencies and reuses `chart_sources` (~15k tokens, 1 hour).
