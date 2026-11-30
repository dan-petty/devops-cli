# Proposal: #7872

## Why
Popeye is not actively maintained (#7872). The newest release of `derailed/popeye` is v0.22.1 of 2025-01-28, and the newest commit on its default branch is of 2025-04-14.

## What Changes
- Polaris replaces Popeye in `devops k8s audit`, the scanner registry and the agent tool, which becomes `scan_polaris`. No alias keeps the old names.
- A failed check of severity `danger` is a HIGH finding. A failed check of severity `warning` is a MEDIUM finding.
- Only Polaris selects the sandbox network profile `kube-api`, and the sandbox binds `/etc/passwd` for no tool.
- The audit table shows the text of a finding with no console markup, so a check ID in brackets stays visible.
- The audit no longer reports a pod in a failed phase, a service with no endpoint, a selector that matches nothing, a CronJob that did not run, or usage above a resource request. Polaris audits configuration only.

## Capabilities
- Modified: `agent-scan-tools`, `command-dry-run-class`, `k8s-audit`, `review-tool-runs`, `review-tool-sandbox`, `scanner-adapters`.

## Impact
A host needs `polaris` on `PATH` for the audit. The devtools image ships it in place of `popeye` (dan-petty/devtools). Until the image of a host holds `polaris`, `devops k8s audit` says that Polaris did not run and exits 1.

## Feasibility
Confirmed on 2026-11-30 with Polaris 10.2.7 on a cluster of Kubernetes 1.37 with 5 nodes:

- In the `kube-api` sandbox profile, with no other network, `polaris audit` wrote its JSON report in 8.5 s.
- Polaris exits 1 with no report when RBAC forbids a list request, the context or the namespace does not exist, or the API server does not answer.
- With `--namespace`, Polaris lists the controllers of every namespace (`CreateResourceProviderFromAPI` in `pkg/kube/resources.go` of v10.2.7 calls `GetAllTopControllersSummary("")`). For each of five namespaces, the namespaced report and the full report, each filtered to the namespace, held the same failed checks.
- `devops k8s audit` of this change ran against the cluster in 11 s and exited 0.

The change fits one pull request.

## Existing Tool Considered
Polaris (`FairwindsOps/polaris`, Apache-2.0, release v10.2.7 of 2026-11-25). The change deletes `src/devops_cli/security/popeye.py`, its constants and its `/etc/passwd` bind.
