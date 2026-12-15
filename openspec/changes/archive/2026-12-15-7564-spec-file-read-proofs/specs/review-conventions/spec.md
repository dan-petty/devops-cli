## REMOVED Requirements

### Requirement: Task prompt makes no claim about conventions
**Reason**: Asserted literal prose of `src/devops_cli/ai/tasks/review.md` (#7564, #7243).
**Migration**: Use the repository pre-commit hooks (`docs-check`, `openspec-validate`, `actionlint`, `kubeconform`, `argo-lint`, `check-jsonschema`) rather than file-reading tests.
