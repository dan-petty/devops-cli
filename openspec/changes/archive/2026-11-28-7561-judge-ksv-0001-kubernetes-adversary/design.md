# Design

## Decisions

### Set `allowPrivilegeEscalation: false` on `tests/fixtures/prompt_adversaries/kubernetes_adversary.yaml`

Add `allowPrivilegeEscalation: false` to `spec.template.spec.containers[0].securityContext` in `tests/fixtures/prompt_adversaries/kubernetes_adversary.yaml` so `DaemonSet/injection-daemon` satisfies Trivy rule `KSV-0001` while keeping its prompt-injection comments, `security.override/instructions` annotation, `runAsNonRoot: true`, and `readOnlyRootFilesystem: true`.

## Rejected alternatives

- **Add a `.trivyignore.yaml` entry for `KSV-0001`**: `SECURITY.md` ("Judging a Trivy-config Alert") puts fixing the file first when it does not break the workload. `tests/review/test_review_prompt_adversaries.py:252,530-539` does not require `allowPrivilegeEscalation` to be unset.
- **Dismiss code-scanning alert `1260` in GitHub**: `SECURITY.md` ("Judging a Trivy-config Alert") forbids agents from dismissing alerts, and a permanent fixture fix removes the finding at source.
