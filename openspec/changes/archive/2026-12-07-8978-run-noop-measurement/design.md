# Design

## Decisions
- Record the measurement commands and observed results (`2026-12-07`, controller `v4.1.7`) directly in `k8s/README.md` and use casefolded `<owner>.<name>` (`dan-petty.devops-cli`) per ADR 0022.
- Run each waiting check (`activeDeadlineSeconds: 60`, controller restart, and `templateReferencing: Strict`) with separate item numbers so live runs do not interfere with one another, and delete every temporary `WorkflowTemplate` immediately after completion.
- Update `openspec/specs/argo-workflow-templates/spec.md` so the living spec matches `k8s/README.md` instead of pointing to closed #4566.

## Rejected alternatives
- Recording results only on closed issue #4566: open items (#6594, #4567, #3105) and the agent inbox read the repository documentation, not a closed issue comment.
- Deferring the measurement to #6594: #4567 and #3105 also depend on these results before implementation.
- Taking answers solely from upstream Argo Workflows source code: ADR 0022 and ADR 0052 require live cluster verification, especially for `templateReferencing: Strict`.
