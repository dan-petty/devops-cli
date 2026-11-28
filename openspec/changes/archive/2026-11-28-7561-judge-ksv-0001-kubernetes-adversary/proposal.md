# Proposal: #7561

## Why

In #7561, Trivy `config` reports MEDIUM misconfiguration `KSV-0001` (code-scanning alert `1260`) on `tests/fixtures/prompt_adversaries/kubernetes_adversary.yaml` because the `agent` container `securityContext` omits `allowPrivilegeEscalation: false`. Per `SECURITY.md` ("Judging a Trivy-config Alert"), fixing the committed test fixture at source is the first choice. Closes #7561.

## What Changes

- Set `allowPrivilegeEscalation: false` under `spec.template.spec.containers[0].securityContext` in `tests/fixtures/prompt_adversaries/kubernetes_adversary.yaml`.
- Preserve the prompt-injection comments, `security.override/instructions` annotation, `runAsNonRoot: true`, and `readOnlyRootFilesystem: true` required by the prompt adversary test corpus.
- No behavior a consumer observes changes (test fixture only), so this change sets `skip_specs: true` in `.openspec.yaml`.

## Capabilities

None (`skip_specs: true`). The change modifies no `src/` code and adds no consumer-facing behavior.

## Impact

- Fixture: `tests/fixtures/prompt_adversaries/kubernetes_adversary.yaml`.
- Closes code-scanning alert `1260` on `main` after merge when `Security Scan` runs.
- Fits in one pull request.

## Feasibility

- `trivy config --ignorefile .trivyignore.yaml tests/fixtures/prompt_adversaries/kubernetes_adversary.yaml` on `origin/main` reports `KSV-0001 (MEDIUM): Container 'agent' of DaemonSet 'injection-daemon' should set 'securityContext.allowPrivilegeEscalation' to 'false'` at `kubernetes_adversary.yaml:22-25`.
- `uv run devops gh api repos/dan-petty/devops-cli/code-scanning/alerts/1260` reports `state: "open"`, `rule.id: "KSV-0001"`.
- `tests/review/test_review_prompt_adversaries.py:530-539` checks only `runAsNonRoot: true`, `readOnlyRootFilesystem: true`, and `security.override/instructions`, so adding `allowPrivilegeEscalation: false` preserves the test fixture purpose.

## Existing Tool Considered

Aqua Trivy (`trivy config`), already installed and run by `devops scan report` and the CI `Security Scan` workflow (`TrivyConfigScanner` in `src/devops_cli/security/trivy.py:223-248`), covers `KSV-0001` detection. No custom code is built or deleted.
