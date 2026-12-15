## REMOVED Requirements

### Requirement: Six verdict labels in docs
**Reason**: Asserted prose of ADR 0021 and `github_project_management.md` (#7564, #7243).
**Migration**: Use the repository pre-commit hooks (`docs-check`, `openspec-validate`, `actionlint`, `kubeconform`, `argo-lint`, `check-jsonschema`) rather than file-reading tests.

### Requirement: Job success page row
**Reason**: Asserted prose of `docs/roadmap/job-success.md` (#7564, #7243).
**Migration**: Use the repository pre-commit hooks (`docs-check`, `openspec-validate`, `actionlint`, `kubeconform`, `argo-lint`, `check-jsonschema`) rather than file-reading tests.
