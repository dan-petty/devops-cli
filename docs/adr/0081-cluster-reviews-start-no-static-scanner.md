---
status: accepted
date: 2026-12-24
decision-makers: [owner]
issue: 11298
supersedes: ["0076"]
body-hash: 4c356e0220d1b43546ce6181db7ebe76abc96100539f3d4899dc3a82a2ec6f60
---

# Cluster reviews start no static scanner

## Context and Problem Statement

[ADR 0076](0076-review-scanners-run-in-a-scan-job.md) decided that the review step of the Service starts one scan Job for each judged head. The parts merged with #8730, but no code of `src/` made `ClusterReviewScanner`, so no scan Job ever ran (#11298). To start it, the review pod needs a new ServiceAccount with a Role that creates Jobs, a kubeconfig and the claim of the Service. The admission policy needs new rules. Meanwhile a daily Workflow refreshed scanner data that nothing read, and the admission policy kept a second Job shape.

The required check `Static Analysis` (`.github/workflows/ci.yml`) already scans each pull request of this repository. `make lint` and `devops scan report` are steps of it:

| Scanner of a review | Check of a pull request |
| --- | --- |
| Gitleaks | A scan of the commit range, and `devops scan report` |
| osv-scanner | Hook `osv-scanner` for `package-lock.json` and hook `uv-audit` for `uv.lock`, and `devops scan report` |
| Trivy, configuration of container files | `trivy config` in `devops scan report`, and the hook `hadolint` for each Dockerfile |
| Kube-linter | Hook `kube-linter`, on the build of `k8s/devops` |
| Bandit | Hook `ruff-check`: the Ruff rules `S`, which port most of the Bandit rules |
| Semgrep | None. CodeQL scans the code with other rules |
| Pluto | None. Hook `kubeconform` refuses an API version that has no schema |
| golangci-lint | None. The only Go file is a test fixture |

The step `devops scan report` sends its findings to code scanning, and a finding fails no check. The other steps fail the check. zizmor is not a scanner of a review. The hook `zizmor` runs it.

## Decision Drivers

- A control that never ran protects nothing, and its parts still cost review and upkeep.
- The review pod of the Service gets no right to make Jobs.
- No scanner of a review runs outside a sandbox.

## Considered Options

- **No scanner in a cluster review; the checks of the pull request scan the change**: chosen.
- **Start the scan Job of ADR 0076**: rejected, because it gives the review pod Job rights, a kubeconfig and the claim of the Service, and it repeats five of the eight scanners.
- **Start the scan Job from the watch round of the Service**: rejected, because the Job shape, the data Workflow and the wait stay, for the three scanners that no check runs. The pod of the round has the claim, the account and the network path, so no pod gets a new right.
- **Direct executor in the runner Job pod**: rejected, because scanners must not run in the shell of the runner pod.
- **`bubblewrap` in a cluster Job pod**: rejected, because the `RuntimeDefault` seccomp profile refuses the `unshare` that user namespaces need.
- **Rootless container runtime inside the pod**: rejected, because cluster Job pods hold no container engine.

## Decision Outcome

Chosen option: "No scanner in a cluster review; the checks of the pull request scan the change", because five of the eight scanners already have a check, and no path of the Service ever used the scan Job.

- **Review step.** The review step of the Service judges the diff. It starts no scanner and waits for no Job.
- **Runner pod.** A review in a runner pod starts no scanner and reports each scanner as not run. The setting `roadmap.implement.in_runner`, which only a runner pod sets, selects this answer.
- **Sandbox.** Each other review keeps `SandboxToolExecutor`. No setting and no parameter gives a review the executor that starts a tool with no sandbox.
- **Runner image.** `RUNNER_TOOLS` names a scanner only when a step of the gate runs it, so `NOT_IN_RUNNER` names Bandit, Semgrep, Pluto and golangci-lint.
- **Admission.** `ValidatingAdmissionPolicy roadmap-service-jobs` admits the runner Job with three containers and no other Job.
- **Accepted gaps.** No check of a pull request runs Semgrep, Pluto or golangci-lint. A Trivy finding in a manifest fails no check, except a ConfigMap that is too large (hook `trivy-configmap-size`). No check runs Kube-linter on a manifest outside the build of `k8s/devops`, such as `k8s/preview`. This record accepts these gaps. A person can run each scanner with `devops review` or `devops scan` on a workstation.
- **Other repositories.** The Service also reviews pull requests of other repositories. The checks of each repository decide which scanners run there.

### Consequences

- Good, because the review pod needs no new right, and the admission policy holds one Job shape.
- Good, because no Workflow writes scanner data that nothing reads.
- Bad, because a finding of Semgrep, Pluto or golangci-lint reaches a pull request only when a person runs the tool.

### Confirmation

- `tests/invariants/test_no_review_scan_job.py` evaluates the admission policy with CEL on the Job of ADR 0076, and fails when a file names a removed part.
- `tests/ai/review/test_review_runner_executor.py` checks that a review in a runner pod starts no command and says so, and that each other review keeps the sandbox.

## More Information

- [ADR 0053](0053-review-findings-come-from-tools-sandbox-checked-facts.md): review findings come from tools, the sandbox and checked facts.
- Workstation commands that stay: `devops review fetch-databases` and `devops review rules fetch`.
- Change: `openspec/changes/archive/2026-12-25-11298-remove-the-review-scan-job/`.

## Status History

2026-12-24: Supersedes ADR 0076 (#11298).

2026-12-30: Fact out of date: `test_no_review_scan_job.py` checks only the admission policy. The search of the files for the names of removed parts is deleted (#12149).
