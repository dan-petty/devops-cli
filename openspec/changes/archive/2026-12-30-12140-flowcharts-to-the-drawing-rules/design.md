# Design

## Decisions

- **A hook and no test.** The issue asked for a pytest that reads the documents. `docs/TESTING.md` permits no test of a committed document (#12148), and a static check is a hook that calls an open tool (#8041).
- **One hook for each limit.** `pygrep` finds a box name of 29 characters, a 16th box and a 7th group, each with one pattern, and the name of the hook tells the limit. The hooks read the box forms with `[`, `(` and `{` of a block that starts with `flowchart`. The published documents use no other form. The names of the groups and the texts on the lines have no hook.
- **The hooks read the root and `docs/`.** D4 and D5 do not apply to a text that only agents read, such as the knowledge base and the change folders.
- **The first flowchart of `ARCHITECTURE.md` has 12 boxes and one group.** With a group for the subsystems, a line went through the name of the group (D6). The text gives the parts of each group.
- **The review flowcharts and the overview run from the top to the bottom.** A box of the site is 180 px wide, so the column of 848 px has a place for three boxes and the lines between them.
- **The table of the checks follows the hooks.** The old flowchart named three checks of CI that no hook and no workflow runs: `python_version`, outdated packages and Bandit. Ruff runs the rules of Bandit (#11113).
- **The telemetry flowchart ends at Grafana.** The old one had a line from Grafana to the DORA metrics. The table below it gives the source of each metric. A dashboard shows only the frequency of the releases, so the row of that metric now names the dashboard.

## Rejected alternatives

- A test in `tests/docs/` that parses each flowchart. It fails only when a document changes, and finds no fault of the product.
- Two flowcharts for the 29 checks. They have no flow, so a table gives them faster (D1).
