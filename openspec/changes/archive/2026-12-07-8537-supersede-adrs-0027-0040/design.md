# Design

## Decisions
- Use ADR number `0060` (next free number on `origin/main` after `0059`).
- Set `kind: tool` with plain-text `Interface:`, `Revisit when:`, and `Exit cost:` paragraphs under `## Leaving the Tool`, remove the obsolete `DEFAULT_PYTHON_VERSION` / `#6410` Bad consequence, and include `## Status History` entries linking supersession bidirectionally with ADRs `0027` and `0040`.
- Recompute and record exact `in_force` ADR count and token total in `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` comment, and set `status: accepted` with the computed `body-hash` upon archiving this OpenSpec change.

## Rejected alternatives
- **Amend ADR 0027 or ADR 0040 in place**: Forbidden by `docs/adr/README.md` because both bodies contradict the current system and ADR 0027 rejects the Helm chart in use.
- **Reuse ADR 0055**: Number `0055` is already taken on `origin/main`.
