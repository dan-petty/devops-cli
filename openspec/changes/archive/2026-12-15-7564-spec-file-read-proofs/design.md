# Design: Replace file-read proofs in living specs

## Approach

- Follow the proof priority order from #6083 and #7564: pre-commit hook command first (`docs-check`, `actionlint`, `zizmor`, `kubeconform`, `argo-lint`, `check-jsonschema`, `bandit-src`, `bandit-tests`, `osv-scanner`), then `devops` CLI command, then live check; remove requirements that only restate document prose or reference deleted files (`roadmap_stage_change.md`, `tests/invariants/test_rumdl_links.py`).
- Keep all scenarios whose tests execute Python source code or validate synthetic/fixture inputs.
- Apply every living spec edit through one OpenSpec change (`## MODIFIED Requirements` and `## REMOVED Requirements`) and archive it via `devops openspec archive`.
- Delete the corresponding sentence-reader tests named by removed requirements and verify each touched test file passes `pytest`.
