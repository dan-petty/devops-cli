## REMOVED Requirements

### Requirement: Onboard document names the deployed Service list
**Reason**: Restates prose of `docs/repos/onboard.md`; verified by `uv run pre-commit run docs-check --all-files --hook-stage manual` (#7564).
**Migration**: Use the repository pre-commit hooks (`docs-check`, `openspec-validate`, `actionlint`, `kubeconform`, `argo-lint`, `check-jsonschema`) rather than file-reading tests.
