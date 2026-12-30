# Proposal: #12137

## Why

The owner asked on 2026-12-30 to formalize the design patterns of dan-petty/technoscaper and to apply them to each dan-petty repository and artifact. `docs/DESIGN.md` has rules for charts and tables. It has no rule for a drawing, an icon or a preview picture, no state for a value with no reading, and no rule for an estimate, a claim or the time of a reading. A target cannot follow a pattern that no document holds.

## What Changes

- `docs/DESIGN.md` gets the drawing rules D1 to D13, the fact rules F1 to F8 and the page rules P1 to P7, the steps to make a picture pair, and a table of the surfaces with and without a drawing.
- The rules C10 and T6, the row Mermaid and the row Status mark agree with the new rules.
- `phosphor-status` and `.status-mark` get a fifth variant for "Not known", with a dashed circle in the neutral color. The web bundle has the same variant.
- ADR 0083 records technoscaper as the drawing tool and the phosphor layer as the page frame.
- The change deletes no internal code. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `design-tokens`: each ground behind text is quiet, and the status mark has five states.
- `shared-report-layout`: the status mark of the report has a dashed circle for "Not known".
- `roadmap-adr-budget`: removed. Its two checks failed for each correct new ADR, or could not fail.

## Impact

- Changed: `docs/DESIGN.md`, `docs/adr/`, `src/devops_cli/design/css/phosphor.css`, `src/devops_cli/design/css/report.css`, `src/devops_cli/templates/report.html.j2`, `web/src/styles.css` with its built bundle, `docs/guidelines/agent-html-artifacts.md`, `tests/design/`.
- `phosphor.css` changes, so each copy that `devops design export` wrote in another repository is one state older than the package until its next export.
- No new dependency, setting, token or network access.

## Feasibility

**Premise verdict:** holds

- `git grep -il technoscaper origin/main -- docs src` prints nothing: the design spec does not name the project.
- Technoscaper at 5604def draws a Mermaid text from its address. The trial of 2026-12-30 drew three texts of 8 to 11 boxes in both styles at 1200 x 630 px, with software rendering. The steps of `docs/DESIGN.md`, run as written, gave a pair of 80 KiB and 326 KiB in 70 seconds.
- The four grounds have an OKLCh chroma of 0.0153 or less in both themes, so rule D11 holds with no change of a token.

## Existing Tool Considered

Technoscaper (MIT) draws the pictures, so the change builds no renderer. ADR 0083 names Isoflow, D2 and Isomer with the reason against each one.
