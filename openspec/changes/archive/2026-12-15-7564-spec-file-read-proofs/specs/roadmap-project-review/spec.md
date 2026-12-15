## REMOVED Requirements

### Requirement: The guideline states the record use
**Reason**: Asserted prose of `docs/guidelines/production-readiness.md` (#7564, #7243).
**Migration**: Use the repository pre-commit hooks (`docs-check`, `openspec-validate`, `actionlint`, `kubeconform`, `argo-lint`, `check-jsonschema`) rather than file-reading tests.
