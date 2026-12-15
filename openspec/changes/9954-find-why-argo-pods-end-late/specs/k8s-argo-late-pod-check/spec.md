# Spec Delta

## Purpose

Find each pod of an Argo Workflow whose `main` container ended more than 20 s after its last pytest summary, from fixtures or the live cluster, and report its times and pod events so a late pod stays visible.

## ADDED Requirements

### Requirement: Late pod reported from summary and finish times
The `devops k8s argo-late-pod-check` command SHALL compare the last pytest summary time in a timestamped `main` container log with the `main` container `terminated.finishedAt` time in the pod status, and SHALL report each delay above 20 s with the pod name, summary time, main container start and finish times, delay and pod events.

#### Scenario: Late pod from fixture
- **WHEN** a test in `tests/commands/k8s/test_k8s_argo_late_pod_check.py` gives pod JSON, event JSON and a timestamped log where the last pytest summary is 21 s before the main container finishes, and runs `uv run devops k8s argo-late-pod-check --pod-json <fixture> --events-json <fixture> --log-file <fixture>`
- **THEN** the command exits nonzero and prints the pod name, the summary time, the finish time, the 21 s delay, the event reason and the event message.

### Requirement: On-time pod passes
The `devops k8s argo-late-pod-check` command SHALL exit 0 when each `main` container finishes within 20 s after its last pytest summary, and SHALL print no late pod.

#### Scenario: On-time pod from fixture
- **WHEN** a test in `tests/commands/k8s/test_k8s_argo_late_pod_check.py` gives pod JSON, event JSON and a timestamped log where the `main` container finishes 5 s after the last pytest summary, and runs `uv run devops k8s argo-late-pod-check --pod-json <fixture> --events-json <fixture> --log-file <fixture>`
- **THEN** the command exits 0 and prints no late pod.

#### Scenario: Exactly 20 s passes
- **WHEN** a test in `tests/commands/k8s/test_k8s_argo_late_pod_check.py` gives a timestamped log where the last pytest summary is 20 s before the `main` container finishes, and runs `uv run devops k8s argo-late-pod-check --pod-json <fixture> --events-json <fixture> --log-file <fixture>`
- **THEN** the command exits 0 and prints no late pod.

### Requirement: A pod without a pytest summary is ignored
The command SHALL not report a pod whose `main` container log holds no pytest summary line, and SHALL not report a pod whose `main` container has no terminated status.

#### Scenario: Pod with no summary
- **WHEN** a test in `tests/commands/k8s/test_k8s_argo_late_pod_check.py` gives a pod with a terminated `main` container and a timestamped log with no pytest summary, and runs `uv run devops k8s argo-late-pod-check --pod-json <fixture> --events-json <fixture> --log-file <fixture>`
- **THEN** the command exits 0 and prints no late pod.

#### Scenario: Pod whose main container is still running
- **WHEN** a test in `tests/commands/k8s/test_k8s_argo_late_pod_check.py` gives a pod whose `main` container has no terminated status, and runs the live query against the mocked cluster
- **THEN** the command reports no late pod for that pod.

### Requirement: Live cluster query uses pod status, events and timestamped logs
The command SHALL read pods with label selector `workflows.argoproj.io/workflow=<workflow>`, their events and their timestamped `main` container logs from the cluster for the named namespace and workflow within `--since`, and SHALL report each late pod that it finds.

#### Scenario: Cluster query options
- **WHEN** a test in `tests/commands/k8s/test_k8s_argo_late_pod_check.py` mocks the Kubernetes client and runs `uv run devops k8s argo-late-pod-check --namespace devops --workflow branch-gate-abc --since 1h`
- **THEN** the command requests pods with label selector `workflows.argoproj.io/workflow=branch-gate-abc`, pod events, and logs with timestamps, and prints the late pods that it finds.

### Requirement: A failed cluster read is not a pass
The command SHALL exit nonzero with the masked error when a pod list, event list or pod log read fails, so a missing read is not a pass.

#### Scenario: A failed log read
- **WHEN** a test in `tests/commands/k8s/test_k8s_argo_late_pod_check.py` mocks the Kubernetes client to raise an API error on the log read and runs the live query
- **THEN** the command exits nonzero and prints the masked error.
