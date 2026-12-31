# Tasks

## 1. The flowcharts

- [x] 1.1 Replace the lists and the chains with a table or a numbered list, and shorten the names of the other flowcharts
  - Verification: `$ uv run devops docs site build --renderer vue --strict`
- [x] 1.2 Look at each flowchart in the light and in the dark theme, and measure its width and its ratio
  - Verification: manual. Open each changed page of the built site in Chromium at 1280 px. No box of a flowchart scrolls to the side, and the ratio is between 1:2.5 and 2.5:1.

## 2. The hooks

- [x] 2.1 Add the hooks `pygrep-mermaid-box-name`, `pygrep-mermaid-box-count` and `pygrep-mermaid-group-count`, and name them in rule D4 of `docs/DESIGN.md`
  - Verification: `$ make lint`
- [x] 2.2 Prove each hook on a scratch page at its limit and one step above it
  - Verification: manual. The hooks exit 0 for a name of 28 characters, 15 boxes and 6 groups, and 1 for 29 characters, 16 boxes and 7 groups.

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
