## REMOVED Requirements

### Requirement: Cluster Secrets section names the dry-run check
**Reason**: Restates prose of `k8s/README.md`; verified by `uv run pre-commit run docs-check --all-files --hook-stage manual` (#7564).
**Migration**: Use the repository pre-commit hooks (`docs-check`, `openspec-validate`, `actionlint`, `kubeconform`, `argo-lint`, `check-jsonschema`) rather than file-reading tests.
