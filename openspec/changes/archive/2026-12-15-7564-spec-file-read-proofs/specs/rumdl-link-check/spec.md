## REMOVED Requirements

### Requirement: Deliberate trailing space of a log prefix moves into prose
**Reason**: Named deleted test `tests/invariants/test_rumdl_links.py` parsing `docs/roadmap/stage.md` (#7564, #7243).
**Migration**: Use the repository pre-commit hooks (`docs-check`, `openspec-validate`, `actionlint`, `kubeconform`, `argo-lint`, `check-jsonschema`) rather than file-reading tests.

### Requirement: Repository docs name MD038 and openspec/specs
**Reason**: Named deleted test `tests/invariants/test_rumdl_links.py` reading docs prose (#7564, #7243).
**Migration**: Use the repository pre-commit hooks (`docs-check`, `openspec-validate`, `actionlint`, `kubeconform`, `argo-lint`, `check-jsonschema`) rather than file-reading tests.
