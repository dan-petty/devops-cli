## ADDED Requirements

### Requirement: Exit handler checks for late pods
WorkflowTemplate `branch-gate` SHALL set `spec.onExit` to a template `late-pod-check`. That template SHALL run `devops k8s argo-late-pod-check` for its own Workflow. The exit handler SHALL run after the DAG ends, also when the Workflow deadline has passed. A late pod, or a failed cluster read, SHALL fail the exit handler and so the Workflow. The `join` pod SHALL not run the check.

#### Scenario: Workflow and RBAC manifest validation
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files`
- **THEN** the three hooks exit 0. Kube-linter accepts the rendered `k8s/devops` base with `k8s/devops/rbac-branch-gate.yaml`. Argo lint accepts `k8s/devops/workflowtemplate-branch-gate.yaml`. These hooks prove that the manifests are valid. They do not prove the read-only requirement.

#### Scenario: Exit handler runs after the Workflow deadline
- **WHEN** an agent submits a temporary WorkflowTemplate copy with `activeDeadlineSeconds: 60`, a step that sleeps 300 s, and an `onExit` template that prints one line, and runs `kubectl -n devops get workflow <name> -o json | jq -e '.status.phase == "Failed" and ([.status.nodes[] | select(.name | endswith(".onExit")) | .phase] == ["Succeeded"])'`
- **THEN** the `jq` command exits 0, so the exit handler pod ran after the deadline, and it exits 1 when no exit handler pod ran.

### Requirement: Exit handler pod reads the cluster with read-only access
WorkflowTemplate `branch-gate` SHALL use ServiceAccount `branch-gate`. Its namespaced Role SHALL allow only `get` and `list` on `pods` and `events`, and `get` on `pods/log`. The Role SHALL hold no Secret, no `pods/exec`, no `create` and no `delete`. The WorkflowTemplate SHALL keep `automountServiceAccountToken: false`. Only the `late-pod-check` template SHALL mount a projected token.

#### Scenario: The Role is read-only after the manifests sync
- **WHEN** an agent runs `for c in "get secrets" "create pods/exec" "delete pods" "create pods"; do kubectl auth can-i $c --as=system:serviceaccount:devops:branch-gate -n devops; done` and then `for c in "get pods" "list events" "get pods/log"; do kubectl auth can-i $c --as=system:serviceaccount:devops:branch-gate -n devops; done`
- **THEN** the first loop prints `no` four times, and the second loop prints `yes` three times. A Role that holds a wider verb or resource prints `yes` in the first loop, so the check fails.

#### Scenario: Only the exit handler template mounts a token
- **WHEN** an agent runs `kubectl get workflowtemplate branch-gate -n devops -o json | jq -e '[.spec.templates[] | select(any(.volumes[]?; .name | startswith("kube-api-access"))) | .name] == ["late-pod-check"]'`
- **THEN** the command exits 0, and it exits 1 when another template holds a token volume or the exit handler holds none.

### Requirement: Pending an agent after the release
An agent SHALL name the cause from one new late pod with its pod events and container times. The build pull request SHALL name the issue with `Plans #9954`, not `Closes #9954`. Issue #9954 SHALL stay open until the agent comment names the cause.

#### Scenario: Post-release live read
- **WHEN** an agent runs `devops k8s argo-late-pod-check --namespace devops --workflow <workflow>` earliest 1 min and latest 45 min after the next branch-gate run that reports a late pod. The 45 min limit keeps the read inside the 1 h Workflow TTL.
- **THEN** the command prints the pod events, the main container start and finish times, the summary time and the delay for a late pod. The agent records the cause in the issue.
