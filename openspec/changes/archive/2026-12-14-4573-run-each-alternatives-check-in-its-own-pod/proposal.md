# Proposal: #4573

## Why

The alternatives check runs inside the roadmap Service pod. A Service rollout waits up to 600 s for active work and then stops the process, so an alternatives check in progress runs again on the next round. Running each alternatives check in its own Argo Workflows pod isolates checks from Service rollouts, keeps the Service pod free of model calls for alternatives, and bounds cluster concurrency with the `research` semaphore and per-item mutex.

## What Changes

- Add WorkflowTemplate `roadmap-alternatives` (`k8s/devops/workflowtemplate-roadmap-alternatives.yaml`) and register it in `k8s/devops/kustomization.yaml`. The template uses semaphore key `research` of ConfigMap `roadmap-limits`, per-item mutex `alternatives-<owner>.<name>-<n>`, `activeDeadlineSeconds: 3600`, `ttlStrategy` (`secondsAfterSuccess: 3600`, `secondsAfterFailure: 691200`), `podGC`, exit-75 retry, an `app-token` init container that mints a token with `ServiceRow.ALTERNATIVES` permissions only, and a main container with no GitHub App private key.
- Add NetworkPolicy `searxng-alternatives-clients` in `k8s/devops/networkpolicy-research.yaml` to allow egress from the alternatives pod to SearXNG in namespace `research` on TCP 8080, and add labels `valkey-client: "true"` and `browser-client: "true"` to the pod.
- Extend `devops gh app-token` with `--row` and `--repo` for `--app service` so the init container mints a repository-scoped token with only the row's permission set, and add `roadmap.alternatives.github_token_file` (`DEVOPS_CLI_ROADMAP_ALTERNATIVES_GITHUB_TOKEN_FILE`) so the main container reads the token file.
- Add `--job-item` to `devops roadmap alternatives` so one pod checks its item only when the round selection returns it (without `item_number`), makes a shallow depth-1 clone into a temporary folder when `--source` is omitted to read deployed inventory paths, installs shared GitHub request windows in `valkey-roadmap`, reads the brain digest before its model call, and restricts token permissions to `ServiceRow.ALTERNATIVES`.
- Add `src/devops_cli/roadmap/alternatives_submit.py` and Workflow builders in `src/devops_cli/k8s/cluster_job.py`, and switch `_run_alternatives_adapter` in `src/devops_cli/roadmap/run.py` to submit one `roadmap-alternatives` Workflow per selected item without waiting while keeping coverage gauges and `brain-sync`.

## Capabilities

- `searxng-service`: admit the alternatives pod (`searxng-alternatives-clients`) on TCP 8080 in namespace `devops`.
- `roadmap-alternatives/run`: submit one `roadmap-alternatives` Workflow per selected item from the Service row, and support `--job-item` one-item pod execution with shallow clone inventory, shared request windows, brain digest read, and `ServiceRow.ALTERNATIVES` token permissions.

## Impact

- Kubernetes manifests in `k8s/devops/` (`workflowtemplate-roadmap-alternatives.yaml`, `kustomization.yaml`, `networkpolicy-research.yaml`).
- Roadmap Service `alternatives` row (`src/devops_cli/roadmap/run.py`, `src/devops_cli/roadmap/alternatives_submit.py`, `src/devops_cli/k8s/cluster_job.py`).
- CLI commands `devops roadmap alternatives` (`--job-item`) and `devops gh app-token` (`--row`, `--repo`), settings (`roadmap.alternatives.github_token_file`), and generated/hand-written docs.

## Feasibility

- Verified `k8s/devops/configmap-roadmap-limits.yaml` defines `research: "1"`, `k8s/devops/roadmap-service/role.yaml` allows `create`, `delete`, `get`, and `list` on `workflows`, and `k8s/devops/roadmap-service/admissionpolicy-workflows.yaml` admits `roadmap-*` WorkflowTemplates with `workflowTemplateRef` and `arguments`.
- Verified `ROW_TOKEN_PERMISSIONS[ServiceRow.ALTERNATIVES]` grants `contents: read` and `issues: write`, `install_shared_windows` installs `RequestWindows` against `valkey-roadmap` as ACL user `sweep`, and `k8s/devops/networkpolicy-research.yaml` already has `browser-check-client` selecting `browser-client: "true"`.

## Existing Tool Considered

Argo Workflows (`https://github.com/argoproj/argo-workflows`, Apache-2.0, verdict `in-use` in ADR 0052 and #4573). The controller already runs in namespace `devops` and provides semaphores, mutexes, deadlines, TTL, pod GC, and exit-code retry. This change adds only the repository WorkflowTemplate, NetworkPolicy, submitter glue, and `--job-item` CLI wiring (estimated 60,000 tokens and 3 hours).
