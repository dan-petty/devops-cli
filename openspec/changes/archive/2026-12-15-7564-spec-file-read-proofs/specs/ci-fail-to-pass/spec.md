## REMOVED Requirements

### Requirement: The contributing guide states the base support file rule
**Reason**: Restates prose of `CONTRIBUTING.md`; replaced by `uv run pre-commit run docs-check --all-files --hook-stage manual` (#7564).
**Migration**: Use the repository pre-commit hooks (`docs-check`, `openspec-validate`, `actionlint`, `kubeconform`, `argo-lint`, `check-jsonschema`) rather than file-reading tests.
