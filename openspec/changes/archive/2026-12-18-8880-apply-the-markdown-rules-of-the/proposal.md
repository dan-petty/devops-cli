# Proposal: #8880

## Why
The design spec asks for sentence-case headings and the table rules T5, T8 and T9. No check holds them: `.rumdl.toml` enabled 3 rules, the dev container used a second Markdown linter, the generator wrote `|---|` rows, `*None*` and a lock emoji, and two check tables differed.

## What Changes
Turn on MD003, MD045, MD055, MD056, MD058, MD060 (compact) and MD063 (sentence case) in `.rumdl.toml`. Fix the generator and `devops docs generate` output. Run `rumdl fmt` on the hand-written Markdown. Use one check table `| Check | Result | Link |`. Write "Pass" in the review report in place of the check-mark emoji. Make the issue-form labels sentence case. Make `.rumdl.toml` the one Markdown config of the editor, pre-commit and CI.

## Capabilities
New capability: `markdown-style`.

## Impact
About 135 Markdown files change by headings and table rows. No anchor of a heading outside the generated files breaks (MD051 passes).

## Feasibility
`rumdl check` finds 0 issues on 821 files and `devops docs check` passes after the change.

## Existing Tool Considered
rumdl, which the project already runs. Rejected: markdownlint-cli2, a second linter.
