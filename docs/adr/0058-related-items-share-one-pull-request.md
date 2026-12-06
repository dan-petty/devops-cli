---
status: accepted
date: 2026-12-06
decision-makers: [owner]
issue: 8310
body-hash: 03d3cb6b0bfbab086c0c9c66097f5528644806daf1109d6af6e2fc44d0666c4e
---

# Related items share one pull request

## Context and Problem Statement

Superseded [ADR 0013](0013-releases-use-release-please-as-it-ships-and-agents-stay-out.md) stated that each topic pull request targets `main` and closes one issue. When several roadmap items edit the same files, opening separate pull requests forces repeated rebases and conflict resolution or risks colliding parallel changes. On 2026-12-01, the owner decided to put related items that edit the same files into one pull request with each issue named in the body. This record replaces the one-issue rule of superseded ADR 0013 without amending a superseded record (`docs/adr/README.md`).

## Decision Drivers

- Related items that edit the same files should ship together in one coherent diff.
- Each delivered item must still keep its own issue record and its own OpenSpec change folder.
- Merge readiness must reject incomplete closing-issue reads, non-items, closed issues, foreign issues, or unarchived changes.

## Considered Options

- **One pull request closes one or more related open items and archives each change folder**: chosen.
- **Merge related issues into a single issue before implementation**: rejected, because existing issues already hold their own OpenSpec changes and tracking records.
- **Share one OpenSpec change folder across several issues**: rejected, because it breaks the repository rule of one change folder per item.
- **Keep one issue per pull request unconditionally**: rejected, because concurrent work on the same files causes avoidable merge conflicts.

## Decision Outcome

Chosen option: "One pull request closes one or more related open items and archives each change folder".

- **Closing keywords.** Each topic pull request targets the default branch and closes one open item, or related open items of the same repository that edit the same files, with its own closing keyword for each issue in the pull request body.
- **Independent records and change folders.** Every closed item retains its own GitHub issue and its own archived OpenSpec change folder in the pull request; unrelated archives and unarchived living spec writes stay blocked.
- **Complete issue read gate.** Grounding verifies every closing issue returned by GitHub and blocks a pull request when `closing.total != len(closing.issues)` so unreadable pages never skip validation.

### Consequences

- Good, because related items modifying overlapping files merge together without manual conflict chains while keeping separate specs and archives.
- Good, because `devops pr monitor` and `devops pr check-readiness` validate every closed issue against repository ownership, open state, item priority label, and archived change rules.
- Bad, because pull requests that link more than `CONST_PR_CLOSING_ISSUES_PAGE` closing issues hit a page completeness blocker unless paginated or bumped.

### Confirmation

`tests/github/test_item_grounding.py`, `tests/github/test_merge_readiness.py`, and `tests/invariants/test_adr_records.py`.

## More Information

- [ADR 0013](0013-releases-use-release-please-as-it-ships-and-agents-stay-out.md): superseded release record that formerly stated the one-issue-per-PR rule.
- [Item grounding rules](../../src/devops_cli/roadmap/grounding.py): implementation of `GROUNDING_RULES`.
