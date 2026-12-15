## REMOVED Requirements

### Requirement: The prompt requires a read before a lack claim
**Reason**: Asserted literal prose of `src/devops_cli/ai/tasks/roadmap_alternatives.md` via `load_task_prompt` (#7564, #7243).
**Migration**: Use the repository pre-commit hooks (`docs-check`, `openspec-validate`, `actionlint`, `kubeconform`, `argo-lint`, `check-jsonschema`) rather than file-reading tests.
