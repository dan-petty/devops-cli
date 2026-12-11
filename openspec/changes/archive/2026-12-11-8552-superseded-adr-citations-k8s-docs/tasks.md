# Tasks: Find superseded ADR citations in k8s and the docs (#8552)

- [x] Widen `tests/invariants/test_adr_superseded_citations.py` to scan `k8s/devops`, `docs` (outside `docs/adr`), `.agents/skills`, `k8s/README.md`, root `*.md`, and `.conf`, with `_HISTORY_EXCEPTIONS` for `("docs/SELF_IMPROVEMENT.md", 1)`.
- [x] Update all superseded ADR citations across `k8s/devops/`, `k8s/README.md`, `docs/`, `CONTEXT.md`, `README.md`, and the three skill roots.
- [x] Update `docs/adr/README.md` and `openspec/specs/adr-records/spec.md` to document the widened scope and `.conf` suffix.
- [x] Verify `test_adr_superseded_citations.py`, `test_skills.py`, `openspec-validate`, `rumdl`, and `devops docs check`.
