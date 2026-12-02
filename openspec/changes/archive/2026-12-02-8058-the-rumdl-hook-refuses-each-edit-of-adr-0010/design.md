# Design

## Decisions
- **Exclude `^docs/adr/\d{4}-` on `rumdl-check` alone**: Aligns the local pre-commit hook with the `docs` CI row, keeps `docs/adr/README.md` under `rumdl-check`, and leaves every other hook checking ADR records unchanged.
- **Keep ADR 0010 status history unchanged here**: Per `AGENTS.md` rule 8, #8053 records the status amendment in its own pull request once this obstacle is removed.

## Rejected alternatives
- **Per-rule rumdl ignore for MD038 on ADR records**: Only hides MD038; any future lint rule on a frozen record body would still block status-history commits.
- **Exclude ADR 0010 alone**: Would fail on other frozen ADR records with style findings.
