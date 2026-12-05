# Design: #5254 Record the docs site builder

## Goals / Non-Goals
- **Goals**: Capture Zensical (`pages.yml`, `#5152`, `#5183`) and its rejected alternatives in ADR 0054 (`kind: tool`), add dated `Status History` links to ADR 0024 and ADR 0025, and keep the `#5049` token budget and ADR index valid.
- **Non-Goals**: Do not retire ADR 0012 (moved to `#8658`) and do not modify the frozen bodies of ADR 0024 or ADR 0025.

## Rejected alternatives
- **Supersede ADR 0024 and ADR 0025**: rejected, because `docs/adr/0024-...` and `docs/adr/0025-...` keep their core token and generated-doc rules in force, and `docs/adr/README.md` allows adding one dated `Status History` line.
- **Inline the full `#5152` study table inside ADR 0054**: rejected, because `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` (`src/devops_cli/config/constants.py:3939`) holds `11300` tokens across 34+ in-force ADRs and `docs/adr/README.md` routes measurements to issues and docs.
