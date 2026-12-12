# Design

## Context

See `proposal.md` for the motivation. The manual is `src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md`. Row 39 is under "Security, Policy, and Telemetry Checks" and has four columns: Check, Result, Measured Behavior and Linked Issue. Row 38 shows the Markdown link form for an upstream report, and row 54 shows two links in one cell, separated by `, `. The capability `openspec/specs/litellm-a2a-kb/spec.md` asks for an upstream bug link on every failed check.

## Goals / Non-Goals

**Goals:**

- Row 39 links `BerriAI/litellm#57192` in the Linked Issue column, next to `dan-petty/devops-cli#9103`.
- The row keeps its Check, Result and Measured Behavior cells.
- The file passes the Markdown hooks and the knowledge base checks.

**Non-Goals:**

- No patch to LiteLLM and no vendored copy. The expansion runs upstream, and the repository holds no LiteLLM package.
- No new row. The existing row already records the limitation.
- No change to `reviewed: "2026-12-08"`. The link cites a report that carries the 1.112.3 measurement; this change runs no new measurement.
- No change to operational rule 4. The `config.yaml` workaround stays as the guidance for 1.112.3.

## Decisions

### Amend row 39

Decision: append the link to the existing row. Row 39 already holds the limitation and the measured header behavior, so it is the correct place for the tracker pointer. Row 38 shows the same pattern: one upstream link in the Linked Issue cell.

### Use the link form of row 54

Decision: write `[dan-petty/devops-cli#9103](https://github.com/dan-petty/devops-cli/issues/9103), [BerriAI/litellm#57192](https://github.com/BerriAI/litellm/issues/57192)` in the cell. Row 54 holds two links in one cell with this separator, so the form follows the file.

### Keep the internal link

Decision: keep `dan-petty/devops-cli#9103` and add the upstream report after it. The internal issue holds the reproduction, the workaround and the repository's record; the upstream report holds the fix tracker. A reader needs both.

## Rejected alternatives

- **Add a second row for the upstream report.** Rejected: the text of row 39 already states the limitation and the two registration paths. A second row would repeat that text and split one defect across two rows.
- **Replace `dan-petty/devops-cli#9103` with `BerriAI/litellm#57192`.** Rejected: the internal issue holds the measured values of 2026-12-08 and the `config.yaml` workaround (`litellm.md:63`). The upstream report does not replace that record.
- **Link `BerriAI/litellm#49427` on row 39.** Rejected: `https://github.com/BerriAI/litellm/issues/49427` reports `X-A2A-{agent}-{header}` forwarding, which is row 38, not the unresolved `os.environ/` reference. The issue comment of 2026-12-08 and the fetched report of 2026-12-12 agree on this difference.
- **Patch the A2A hop in this repository.** Rejected: `grep -n litellm pyproject.toml` prints no line, and `git grep -n resolve_a2a_hop_auth_header` matches only the manual text. The gateway is the image `ghcr.io/berriai/litellm:1.112.3` (`litellm.md:26`), and a local patch would fork upstream code that the next image replaces (AGENTS.md rule 3).

## Risks / Trade-offs

- **The upstream report closes with no fix.** The row keeps `dan-petty/devops-cli#9103` and the `config.yaml` workaround, so the guidance stands. A reader still reaches the internal issue.
- **The `reviewed` date is older than the link.** The link adds no measurement and claims none. The report it cites was opened on the same day as the measurement.
- **A later edit removes the link.** The post-merge check in `tasks.md` runs the grep again and posts the row on #9103.

## Migration Plan

No migration. The change edits one table cell. Revert by restoring the previous cell text.

## Open Questions

None.
