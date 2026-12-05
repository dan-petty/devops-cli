# Tasks: #5254

## 1. Record the docs site builder (docs)

- [x] 1.1 Write `docs/adr/0054-zensical-builds-the-docs-site-through-github-pages.md` with MADR 4 front matter, `kind: tool`, `Considered Options` (`Zensical`, legacy Jekyll, Material for MkDocs, Sphinx with Furo, Astro Starlight, `mike`), `Confirmation`, `Leaving the Tool`, and `body-hash`.
  - Verification: `$ uv run pytest tests/invariants/test_adr_records.py -q`
- [x] 1.2 Append one dated `Status History` line linking ADR 0054 to ADR 0024 and ADR 0025, regenerate `docs/adr/README.md`, and update `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` count/token comment in `src/devops_cli/config/constants.py`.
  - Verification: `$ uv run pytest tests/invariants/test_adr_records.py tests/invariants/test_adr_superseded_citations.py tests/roadmap/test_roadmap_adr.py -q && uv run devops docs check`

## Workflow follow-up

- Retirement of ADR 0012 is tracked in #8658.
