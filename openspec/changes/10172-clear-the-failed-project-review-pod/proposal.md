# Proposal: #10172

## Why

The warning alert `KubePodPhaseFailed` stayed active for 28 minutes for the pod `project-review-1797332820-due-review-2969227403` of namespace `devops` (#10172). The pod belongs to a Workflow `project-review`, and no Job owns it. The alert fires when a Workflow pod stays in the phase Failed for 15 minutes, and it ends when the failed Workflow and its pods leave the cluster (`ttlStrategy` of one hour).

The pod failed for the cause of #10054: the hourly run of the review reads the Alertmanager silences, the connection is refused, and the raw `httpx2.ConnectError` ends the review with exit status 1. A new pod of the same kind fails each hour (`kubectl -n devops get cronworkflow project-review -o jsonpath='{.status.succeeded} {.status.failed}'` printed `0 119` on 2026-12-16), so the alert recurs after each TTL. The pod is not a fault of its own, and the alert is not a fault of the rule.

## What Changes

- This change adds no file of its own. The code, the manifest and the document that stop the failed runs are the change `10054-project-review-alertmanager-egress`, which the same pull request delivers.
- The change has no spec delta, because it alters no behavior that a consumer observes. The spec deltas of the change of #10054 hold the observable behavior.
- The change fits one pull request, the pull request of #10054, which edits the same files.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- After the release with the change of #10054 is deployed, the runs of `project-review` end Succeeded, no new pod ends Failed, and the last failed pod leaves the cluster one hour after its Workflow ended. The alert `KubePodPhaseFailed` for `project-review` pods then ends.
- No pod, image, schedule, setting, metric or alert rule changes.

## Feasibility

- The pod of the issue is a pod of a Workflow `project-review`: its name has the form `project-review-<time>-due-review-<id>`, and its alert text says that no Job owns it. `kubectl -n devops get pods -o 'custom-columns=NAME:.metadata.name,PHASE:.status.phase,OWNER:.metadata.ownerReferences[0].kind'` lists the newest pod of the same form in the phase `Failed`, with the owner kind `Workflow`.
- The cause of a pod of this form is in its log: the log ends with `httpx2.ConnectError: [Errno 111] Connection refused` from `fetch_alertmanager_silences`. The proof and the fix are in the change of #10054.
- The issue has no cause of its own. The alert rule is in dan-petty/homelab and reports the pod as designed.

## Existing Tool Considered

The alternatives check of #10172 gives the verdict `none`. The runbook text of the alert says that the pod stays for the reading and that a person deletes it when the cause is known. A deletion of the pod removes only the symptom, because the next hourly run fails again. The change builds nothing and deletes no internal code.
