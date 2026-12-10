# Spec Delta

## MODIFIED Requirements

### Requirement: Nightly Argo WorkflowTemplate and CronWorkflow for GitHub settings drift
`k8s/devops/` SHALL provide WorkflowTemplate and CronWorkflow `github-settings-drift`, listed in `k8s/devops/kustomization.yaml`. The WorkflowTemplate SHALL resolve the stacks with `devops tf drift-stacks --json`, run parallel stack checks with `automountServiceAccountToken: false` as ServiceAccount `github-settings-drift`, `DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK=true`, `KUBE_IN_CLUSTER_CONFIG=true`, and `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` only.

#### Scenario: Manifest validation passes and stacks resolve from config
- **WHEN** `kubeconform`, `kube-linter`, and `argo-lint` validate `k8s/devops/`
- **THEN** all validators pass with nested timeouts (`tofu` < step < `activeDeadlineSeconds`) and parallel steps over `tf/github/` stacks

## ADDED Requirements

### Requirement: The plan-stack container main mounts the token of its ServiceAccount
Template `plan-stack` SHALL define the projected volume `kube-api-access`, with the sources `serviceAccountToken` (`path: token`, `expirationSeconds: 3600`), ConfigMap `kube-root-ca.crt` (item `ca.crt`) and the downward API item `metadata.namespace`, and SHALL mount it read-only at `/var/run/secrets/kubernetes.io/serviceaccount` in container `main` only. No other template SHALL hold that volume or that mount, so `init` and `wait` keep the token of executor ServiceAccount `argo-executor`.

#### Scenario: The validators accept the template and its one token mount
- **WHEN** `uv run devops k8s lint k8s/devops`, `uv run pre-commit run kubeconform --hook-stage manual --all-files`, `uv run pre-commit run argo-lint --hook-stage manual --all-files` and `uv run python -c "import yaml, sys; s = yaml.safe_load(open('k8s/devops/workflowtemplate-github-settings-drift.yaml'))['spec']; t = {x['name']: x for x in s['templates']}; p = t['plan-stack']; src = [v for v in p['volumes'] if v['name'] == 'kube-api-access'][0]['projected']['sources']; mounts = [m['mountPath'] for m in p['container']['volumeMounts']]; print(s['automountServiceAccountToken'], [list(k) for k in src], mounts); sys.exit(0 if s['automountServiceAccountToken'] is False and len(src) == 3 and mounts.count('/var/run/secrets/kubernetes.io/serviceaccount') == 1 and all('kube-api-access' not in [v['name'] for v in t[n].get('volumes', [])] for n in t if n != 'plan-stack') else 1)"` run
- **THEN** each command exits 0, the probe prints `False` with the sources `serviceAccountToken`, `configMap` and `downwardAPI`, and the one mount of `/var/run/secrets/kubernetes.io/serviceaccount` is in container `main` of `plan-stack`

#### Scenario: The live plan-stack pod holds the token of the ServiceAccount
- **WHEN** an agent runs `argo -n devops submit --from cronwf/github-settings-drift`, or reads the next scheduled run, after Argo CD syncs the release that holds the new WorkflowTemplate
- **THEN** `kubectl -n devops get pod <pod> -o json | jq -c '[.spec.containers[], .spec.initContainers[] | {name, mounts: [.volumeMounts[].mountPath]}]'` lists `/var/run/secrets/kubernetes.io/serviceaccount` for `main`, the log of `main` names no missing token file, and node `plan-stack(...)` ends `Succeeded` or `Failed` with a real plan diff
