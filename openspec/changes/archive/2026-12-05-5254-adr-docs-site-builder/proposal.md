# Proposal: #5254

## Why
The ADR set has no accepted record for the docs site builder. [ADR 0024](docs/adr/0024-the-project-owns-its-design-tokens-in-the-dtcg-format-and-style-dictionary-builds-them.md) still states a stale Jekyll reason in its body, and [ADR 0025](docs/adr/0025-generated-documents-stay-in-git-and-the-project-brain-cites-them.md) only notes the Zensical change in Status History without a dedicated record.

## What Changes
- Add `docs/adr/0054-zensical-builds-the-docs-site-through-github-pages.md` (`kind: tool`) recording Zensical through `.github/workflows/pages.yml` (`chosen.`), the legacy Jekyll build of `main:/docs` (`rejected, because ...`), and the other generators evaluated in `#5152` (`Material for MkDocs`, `Sphinx with Furo`, `Astro Starlight`, and `mike`), plus `Confirmation` and `Leaving the Tool`.
- Add one dated `Status History` line linking ADR 0054 in ADR 0024 and ADR 0025 without changing their frozen bodies.
- Update `docs/adr/README.md` with `uv run devops docs generate` and update the ADR count/token comment on `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` in `src/devops_cli/config/constants.py`.

## Capabilities
- None (`skip_specs: true`; ADR record and Status History additions only).

## Impact
- `docs/adr/0054-zensical-builds-the-docs-site-through-github-pages.md`, ADR 0024, ADR 0025, `docs/adr/README.md`, `src/devops_cli/config/constants.py`.

## Feasibility
Confirmed against `origin/main` in `w-5254`: ADRs 0001–0053 exist (`0054` is next), `zensical.toml` and `.github/workflows/pages.yml` run `uv run devops docs site build --strict` using Zensical (`pyproject.toml`), and `#5152` evaluated Jekyll, Material for MkDocs, Sphinx with Furo, Astro Starlight, and `mike`.

## Existing Tool Considered
Uses MADR 4 (`docs/adr/README.md`) and `uv run devops docs generate`. Zero new dependencies or runtime code (`0` tokens to maintain).
