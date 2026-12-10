# Proposal: #9343

## Why

Each run of CronWorkflow `github-settings-drift` ends Failed at `tofu init`, so no stack gets a plan and `GitHubSettingsDriftFailed` fires each day (#9343). Container `main` of step `plan-stack` holds no ServiceAccount token, and `tofu init` of the root `tf/github/dan-petty` reads its state Secret in namespace `tofu-state` through the `kubernetes` backend. The log of workflow `github-settings-drift-x8ns9` of 2026-12-10 shows `Error: open /var/run/secrets/kubernetes.io/serviceaccount/token: no such file or directory`. WorkflowTemplate `github-settings-drift` sets `spec.automountServiceAccountToken: true` (`k8s/devops/workflowtemplate-github-settings-drift.yaml:19`), and that value has no effect: Argo Workflows copies the field to the pod only when it is `false` (`workflow/controller/workflowpod.go:1830-1832` of tag v4.1.7), so the pod field stays empty and ServiceAccount `github-settings-drift` of dan-petty/homelab decides, which sets `false`. Decision 4 of the design of #5328 (`openspec/changes/archive/2026-12-08-5328-github-settings-drift/design.md:8`) and the requirement `Nightly Argo WorkflowTemplate and CronWorkflow for GitHub settings drift` (`openspec/specs/github-settings-drift/spec.md:10`) both expect the token from that field, so they state a behavior that the cluster does not have. The live checks of #9323 and #9284 need node `plan-stack(...)` Succeeded, or Failed with a real plan diff, so this fault blocks them.

## What Changes

- Template `plan-stack` of `k8s/devops/workflowtemplate-github-settings-drift.yaml` gains the projected volume `kube-api-access`, with the three sources `serviceAccountToken` (`path: token`, `expirationSeconds: 3600`), ConfigMap `kube-root-ca.crt` (item `ca.crt` at `ca.crt`) and the downward API item `metadata.namespace` at `namespace`, in the form of `k8s/devops/roadmap-service/deployment.yaml:247-260`.
- Container `main` of `plan-stack` mounts that volume read-only at `/var/run/secrets/kubernetes.io/serviceaccount`. No other container mounts it: `init` and `wait` keep the token of executor ServiceAccount `argo-executor` that Argo mounts for them, and `resolve-stacks` reads no Kubernetes API.
- `spec.automountServiceAccountToken` changes from `true` to `false` (`k8s/devops/workflowtemplate-github-settings-drift.yaml:19`). `false` is the one value that Argo copies to the pod (`workflow/controller/workflowpod.go:1830-1832`), so the pod sets the field and Kubernetes automounts no token in any container; the manual mount is then the only token of `main`.
- `tests/k8s/test_github_settings_drift.py` loses the assertion `spec["automountServiceAccountToken"] is True` (`:171`), which the new value makes fail, and gains no assertion of the manifest, because `docs/TESTING.md:61-62` gives the form of a manifest to the hooks `kube-linter` and `kubeconform` and to review.
- `.trivyignore.yaml` loses the `KSV-0036` entry of the file (`:63-67`): with `automountServiceAccountToken: false` and the manual mount, Trivy 0.77.0 reports no finding for it, so the entry would hide nothing.
- Decision 4 of the archived design of #5328 (`:8`) names the manual mount in place of the field that has no effect.
- The change alters a manifest that a consumer of the cluster observes, so it carries a delta on the capability `github-settings-drift`. It adds no command, no option and no message of `devops`.
- It fits one pull request.

## Capabilities

### Modified Capabilities

- `github-settings-drift`: the requirement `Nightly Argo WorkflowTemplate and CronWorkflow for GitHub settings drift` names `automountServiceAccountToken: false` in place of `true`, and the new requirement `The plan-stack container main mounts the token of its ServiceAccount` holds the projected volume `kube-api-access` and its one mount.

## Impact

- `k8s/devops/workflowtemplate-github-settings-drift.yaml`: `spec.automountServiceAccountToken` (`:19`), the `volumeMounts` of the `plan-stack` container (`:172-179`) and the `volumes` of `plan-stack` (`:187-198`). The `steps` template, `resolve-stacks`, the timeouts, the environment and the resources stay as they are.
- `tests/k8s/test_github_settings_drift.py:171`: one assertion deleted.
- `.trivyignore.yaml:63-67`: one entry deleted.
- `openspec/changes/archive/2026-12-08-5328-github-settings-drift/design.md:8`: one sentence corrected.
- `openspec/specs/github-settings-drift/spec.md`: the living spec, which `openspec archive` writes from the delta of this change. No task edits it.
- ServiceAccount `github-settings-drift` and its Role in namespace `tofu-state` of dan-petty/homelab stay as they are. No permission, image, dependency or NetworkPolicy changes. Size: about 15 lines of YAML, one test assertion, one ignore entry and one sentence.

## Feasibility

- The field has no effect, read in the controller source at the tag of the cluster. `argo version` of this checkout prints `argo: v4.1.7`, the version that the issue names for the controller. `workflow/controller/workflowpod.go:1824-1832` of tag v4.1.7 reads the value of the template, else of the workflow spec, and copies it to the pod only in `if automountServiceAccountToken != nil && !*automountServiceAccountToken`. For `true`, `pod.Spec.AutomountServiceAccountToken` stays nil and the ServiceAccount decides.
- The token of `init` and `wait` comes from an explicit volume, not from the field. The same function appends the Secret volume `common.ServiceAccountTokenVolumeName` of the executor ServiceAccount when `executorServiceAccountName != ""` (`:1834-1847`), and the executor containers mount it at `common.ServiceAccountTokenMountPath` (`:1307-1314`). The mounts that the issue records agree: `init` and `wait` mount `/var/run/secrets/kubernetes.io/serviceaccount`, and `main` mounts no such path.
- The ServiceAccount is not in this repository. `grep -rn github-settings-drift k8s/` finds the WorkflowTemplate, the CronWorkflow, the alert rule and the `k8s/README.md` rows, and no ServiceAccount. The issue names `k8s/argo-workflows/rbac-devops.yaml` of dan-petty/homelab, whose `automountServiceAccountToken: false` is the value that applies today.
- The pod of `plan-stack` may reach the API server. NetworkPolicy `argo-workflow-egress` (`k8s/devops/networkpolicy.yaml:125-151`) selects each pod that holds the label `workflows.argoproj.io/workflow` and admits egress TCP 6443. `src/devops_cli/tf/env.py:9-10` gives the `tofu` child `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` (the fix of #9323), so the in-cluster configuration of client-go reads the token file.
- The fixed manifest passes the validators of the repository. A copy of the file with `automountServiceAccountToken: false` and the projected volume of this plan passes `argo lint --offline` (`no linting errors found!`), `kubeconform -strict` v0.8.0 with the schema location of the `kubeconform` hook (`1 resource found in 1 file - Valid: 1`) and `kube-linter` 0.8.3 with `.kube-linter.yaml` (`No lint errors found!`).
- The Trivy entry goes with the finding. `trivy config --skip-check-update --severity MEDIUM,HIGH,CRITICAL --format json k8s/devops/workflowtemplate-github-settings-drift.yaml` with Trivy 0.77.0 reports `KSV-0036 Protecting Pod service account tokens` at the `spec` of line 13 on this tree, and the same scan of the copy of the plan prints `findings 0`.
- The state of the live cluster comes from the issue and not from this checkout, which reaches no cluster. The live proof of the token is the `Pending an agent` bullet of `tasks.md`.
- `openspec validate 9343-mount-the-serviceaccount-token-in-the --strict` passes on the artifacts of this folder.

## Existing Tool Considered

Argo Workflows v4.1.7, a Kubernetes projected volume and Trivy cover the need, and the cluster and the checks of the repository run all three. The alternatives check of 2026-12-10 in the issue body holds the verdict `none` with `Tool: none found`: Kyverno was the only candidate, and it mutates pods cluster-wide, so it does not mount a token in one container of one Argo template. The change builds no code, and it adds no component to keep: about 15 lines of YAML in one WorkflowTemplate, one test assertion, one Trivy entry and one sentence. A mutating policy would add a cluster-wide webhook, its own upgrades and a review of its rules, and it would still name the one container that the volume goes to. No internal code is deleted: the change deletes one test assertion and one ignore entry.
