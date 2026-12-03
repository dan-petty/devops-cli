# Proposal: #8208

## Why

`devops tf init tf/github/dan-petty` fails with "invalid configuration: no configuration has been provided", and plain `tofu init` works. `run_subprocess` filters the environment of a child. It keeps `KUBECONFIG` but drops `KUBE_CONFIG_PATH`, `KUBE_CTX` and `GITHUB_TOKEN`. The OpenTofu Kubernetes backend reads `KUBE_CONFIG_PATH` and `KUBE_CTX`, not `KUBECONFIG`. `devops tf converge` (#8164) built its own `kube_env` for this. The other commands had none.

## What Changes

- `src/devops_cli/tf/env.py` holds one helper, `tf_child_env`. A root with `backend "kubernetes"` (read with python-hcl2 for `*.tf` and with json for `*.tf.json`) gets `KUBE_CONFIG_PATH` and `KUBE_CTX`, found with no edit: the variable, else `KUBECONFIG`, else `~/.kube/config`, and the current context of kubectl. A placeholder (`<...>` or `...`) counts as unset. `KUBE_CONFIG_PATHS` and `KUBE_IN_CLUSTER_CONFIG` pass as they are. `KUBE_TOKEN` and `KUBE_HOST` never pass.
- A `tf/github` root gets the `GITHUB_TOKEN` of a person. An agent gets none from its environment: its plan keeps the reader token.
- `init`, `plan`, `apply`, `destroy`, `output`, `import`, `state`, `show`, `force-unlock`, `drift` and `graph` use the helper. `converge` builds its `kube_env` on `kube_backend_env` of the same module and keeps its reach check.
- The generic allowlist of `run_subprocess` does not change.

## Capabilities

### Modified Capabilities

None. The change adds no requirement.

## Impact

- `devops tf init` and the other state commands work on a root with the Kubernetes backend.
- A person that sets `KUBECONFIG` now has it used by `converge`, as kubectl does.

## Feasibility

- The OpenTofu docs name `KUBE_CONFIG_PATH`, `KUBE_CONFIG_PATHS`, `KUBE_CTX`, `KUBE_IN_CLUSTER_CONFIG`, `KUBE_HOST` and `KUBE_TOKEN` as the variables of the backend. The tests in `tests/tf/test_env.py` fail before the change (no module) and pass after it.

## Existing Tool Considered

python-hcl2 (already a dependency) reads the backend block. No regex and no new dependency.
