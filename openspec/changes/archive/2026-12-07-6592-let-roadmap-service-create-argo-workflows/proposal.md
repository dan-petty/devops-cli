# Let the roadmap Service create Argo Workflows

## Why

Closes #6592. The roadmap Service cannot make Argo Workflows in namespace `devops`. ADR 0049 says the router and the sweep make the units, and ADR 0052 moves each roadmap job to a WorkflowTemplate. Three gaps on `main` stop this: Role `roadmap-service-jobs` has no rule for `argoproj.io`, no admission policy limits the Workflows that the Service makes, and ConfigMap `roadmap-limits` holds only `steward`, while ADR 0049 sets four semaphores. #3105, #4567, #4568, #4573 and #6594 wait for this item.

## What Changes

- Role `roadmap-service-jobs` gets one rule: API group `argoproj.io`, resource `workflows`, verbs `create`, `delete`, `get` and `list`. It gets no `patch` or `update`, and no rule for `workflowtemplates`.
- ValidatingAdmissionPolicy `roadmap-service-workflows` and a binding of the same name (`k8s/devops/roadmap-service/admissionpolicy-workflows.yaml`, listed in the kustomization): `failurePolicy: Fail`, the actions `Deny` and `Audit`, sync wave `-1`, namespace `devops`. A `matchConditions` entry limits it to the user `system:serviceaccount:devops:roadmap-service`. It admits a `CREATE` of a Workflow only when its `spec` holds `workflowTemplateRef` with only a `name` that starts with `roadmap-`, optionally `arguments`, and no other key.
- ConfigMap `roadmap-limits` gets `agent: "2"`, `research: "1"` and `triage: "1"`, and keeps `steward: "1"`.
- `docs/CLUSTER.md` and `k8s/README.md` state the Role rule, the policy and the four keys.
- The capability `roadmap-service-workflows` states the rules.

## Capabilities

- `roadmap-service-workflows`: the Role, the admission policy and the semaphore keys of the Workflows of the Service.

## Impact

The Service gets the permission to make a Workflow of a `roadmap-*` template. No code of the Service makes a Workflow yet, so no behavior changes until the items that wait for this one land. The policy refuses `templates`, `podSpecPatch`, `volumes` and `serviceAccountName` in a Workflow of the Service. The CronWorkflows and persons keep their rules.

## Feasibility

`kubectl apply --dry-run=server -f k8s/devops/roadmap-service/admissionpolicy-workflows.yaml` accepts the policy and its binding, and the API server type-checks the CEL. `kubeconform` and `kube-linter` pass on the rendered product base. The live checks of the issue need the release tag, because Argo CD syncs `k8s/devops` at a release tag, and are left to an agent after the release.

## Existing Tool Considered

Kubernetes RBAC gives the permission, and ValidatingAdmissionPolicy gives the `spec` rule. Both are in use in this repository (`admissionpolicy.yaml`, `admissionpolicy-workflowtemplate.yaml`). Argo Workflows gives the semaphore ConfigMap and `templateReferencing: Strict`. Kyverno would add a controller for one rule. No code is added.
