# Proposal: #10054

## Why

Every run of CronWorkflow `project-review` ends Failed (#10054, #10172). #10054 reports the warning `ArgoWorkflowFailed` for the WorkflowTemplate `project-review`. #10172 reports the warning `KubePodPhaseFailed` for the pod `project-review-1797332820-due-review-2969227403` of the same Workflow. Both alerts have one cause.

The CronWorkflow has 0 succeeded and 117 failed runs. The log of the newest failed pod ends with `httpx2.ConnectError: [Errno 111] Connection refused`. The call path is `evaluate_sre`, `_read_alertmanager_silences` (`src/devops_cli/roadmap/project_review/sre.py`), then `fetch_alertmanager_silences` (`src/devops_cli/roadmap/incident.py`). #10140 added this read of the Alertmanager silences, and no run has succeeded since.

Three faults make one failure:

1. **Egress.** `k8s/devops/networkpolicy-project-review.yaml` allows egress only to `monitoring` on TCP 9090 and to `logging` on TCP 3100. No rule allows Alertmanager on TCP 9093, and no other policy of namespace `devops` selects the pods for that port.
2. **Ingress.** The policy `monitoring-default-perimeter-ingress` in namespace `monitoring` admits the `project-review` pods on TCP 9090 only. Its rule for TCP 9093 admits only the pods with `app.kubernetes.io/name: roadmap-incident`. This policy belongs to the repository dan-petty/homelab, so a pull request of that repository changes it.
3. **Error handling.** `fetch_alertmanager_silences` lets the raw `httpx2` error leave. `_read_alertmanager_silences` catches only `DevOpsCLIError`. The error ends the whole review with exit status 1, in place of the recorded fact `SilenceReadFact` with status `error` that the code already builds for a failed read.

The third fault turns a missing optional read into a failed run. A review of a week needs the silences only to decide whether a firing alert is silenced. This change fixes the third fault, and it fixes the first fault in this repository. The second fault stays a change of dan-petty/homelab (see the Workflow follow-up of the tasks).

## What Changes

- **A failed Alertmanager read raises `ServiceRequestError`.** `fetch_alertmanager_silences` and `fetch_alertmanager_state` in `src/devops_cli/roadmap/incident.py` send each GET through one helper that maps each `httpx2.HTTPError` to `ServiceRequestError` with `service_error` of `devops_cli.http.retry`. The message names the service, the attempts, and the HTTP status or the network error. For a network error, it also names the setting `roadmap.incident.alertmanager_url`. `_read_alertmanager_silences` is not edited: it already turns a `DevOpsCLIError` into a `SilenceReadFact` with status `error`.
- **The incident step keeps its behavior.** `devops roadmap step incident` already catches `DevOpsCLIError` and `httpx2.HTTPError`. Its error line now holds the one-line message of `ServiceRequestError` in place of the text of the raw error.
- **Egress to Alertmanager.** `k8s/devops/networkpolicy-project-review.yaml` gets a second rule: namespace `monitoring`, pods `app.kubernetes.io/name: alertmanager`, TCP 9093. It has the form of `k8s/devops/networkpolicy-roadmap-incident.yaml`.
- **Document.** `docs/CLUSTER.md` names the new egress rule.
- **Test.** The test `test_project_review_manifests_match_contract` asserts the ports of the policy. `docs/TESTING.md` forbids a test of a manifest value, and the assertion fails after the new rule. The change deletes that one assertion.
- **Not changed.** The retry rule and the SIGTERM handling in the design of #10054 are not part of this change (see Feasibility).

The change alters the behavior of code and a manifest, which a consumer observes, so it carries spec deltas. The change fits one pull request in this repository. The ingress rule is a pull request of dan-petty/homelab.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-project-review-sre`: adds the requirement that an Alertmanager that does not answer ends the silence read as an `error` fact and does not stop the review.
- `roadmap-incident`: adds the requirement that a failed Alertmanager read raises `ServiceRequestError`.
- `roadmap-project-review-schedule`: modifies the requirement of the egress policy of `project-review` to allow TCP 9093 to the Alertmanager pods.

## Impact

- A run of `project-review` ends Succeeded when Alertmanager does not answer. The review records the silence read as `error` and reads each alert as unsilenced. A critical alert that a silence covers can then show as an incident candidate in that review.
- When the ingress rule of dan-petty/homelab is in force, the review reads the silences again and the fact is `ok`.
- The alerts `ArgoWorkflowFailed` and `KubePodPhaseFailed` end after the first successful run, when the failed Workflow and its pods leave the cluster (`ttlStrategy` of one hour).
- The error line of `devops roadmap step incident` changes for a failed Alertmanager read. The exit status stays 1.
- No pod, image, schedule, setting, metric or alert rule changes.

## Feasibility

- **The run history.** `kubectl -n devops get cronworkflow project-review -o jsonpath='{.status.succeeded} {.status.failed}'` printed `0 117` on 2026-12-16.
- **The cause of a run.** `kubectl -n devops logs project-review-1797383220-due-review-2978306521 -c main` ends with the stack `sre.py:788 evaluate_sre`, `sre.py:421 _read_alertmanager_silences`, `incident.py:314 fetch_alertmanager_silences` and `httpx2.ConnectError: [Errno 111] Connection refused` (image `v0.370.5`). The pod ends with exit status 1, so the retry rule of the template for exit status 75 does not apply.
- **The base reproduces the fault.** The two new tests fail on `origin/main` with the same raw errors: `httpx2.ConnectError: Connection refused` and `httpx2.HTTPStatusError: Server error '503 Service Unavailable'`. `uv run pytest -n 4 tests/roadmap/project_review/test_review_sre.py -k does_not_answer` shows both.
- **The egress side.** `kubectl -n devops get networkpolicy` lists no policy for the port 9093 of the `project-review` pods. `devops-default-perimeter-egress` allows DNS, namespace `llm` (4000, 6379, 6333), namespace `otel` (4318) and TCP 443 only. `argo-workflow-egress` allows TCP 6443 and TCP 8333 only. The Alertmanager pod carries the label `app.kubernetes.io/name: alertmanager`, and the Service `prometheus-alertmanager` in `monitoring` listens on TCP 9093.
- **The ingress side.** `kubectl -n monitoring get networkpolicy monitoring-default-perimeter-ingress -o json` holds one rule for TCP 9093. Its peer is namespace `devops` with the pod label `app.kubernetes.io/name: roadmap-incident`. The peer of the `project-review` pods (labels `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: project-review`) has only TCP 9090. The rules are in `k8s/monitoring/networkpolicy.yaml` of dan-petty/homelab (rules 8 and 10). A blocked pod gets `Connection refused` in this cluster, not a timeout: the archived change `9732-mcp-server-tool-paths` records the same answer from a pod that no ingress peer admits.
- **The design of the issue does not match.** The section Proposed design of #10054 assumes a preemption by a service pod and asks for exit 75 on SIGTERM. The log shows no SIGTERM and no preemption: the pod raised a `ConnectError` in the code. A retry of exit 75 cannot change an exit status 1, and the 117 failed runs show the fault is stable. This change does not build that design. The premise of #10054 ("the cause is in the logs of the failed run in Loki") holds: the log names the cause above.
- **#10172 has the same cause.** The pod of #10172 is a pod of the Workflow `project-review` in phase Failed, and `KubePodPhaseFailed` fires when a Workflow pod stays in that phase for 15 minutes.

## Existing Tool Considered

The alternatives checks of #10054 and #10172 give the verdict `none`: no open, maintained tool covers the need. The need is covered by code and by an API that this project already uses. `service_error` in `src/devops_cli/http/retry.py` maps an `httpx2` error to `ServiceRequestError`, and the Kubernetes NetworkPolicy API holds the egress rule. The change builds nothing new. The written cost is one helper of about 15 lines, one rule of 8 lines, two tests and one assertion removed: about 20,000 tokens and one hour. The change deletes the port assertion of `test_project_review_manifests_match_contract` and the two raw `raise_for_status` calls of the two fetch functions.
