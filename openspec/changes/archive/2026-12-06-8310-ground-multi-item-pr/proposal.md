# Proposal: #8310

## Why
`src/devops_cli/roadmap/grounding.py` (`closes_one_issue`) currently blocks any pull request that closes more than one roadmap item. When related items edit the same files, opening one pull request per item causes overlapping concurrent edits or stalls sequential merges.

## What Changes
- Rename `closes_one_issue` to `closes_at_least_one_issue`, delete `grounding_closes_several_issues`, and require `closing_issues_were_read` to block incomplete closing-issue reads (`closing.total != len(closing.issues)`).
- Update `Grounding` (`issues` and `own_issues`) and item rules (`closes_an_issue_of_its_repository`, `closes_an_open_issue`, `closes_an_item`, `archives_its_change`, `writes_only_its_own_record`) to judge every closed issue of the pull request.
- Record the rule in a new standalone ADR (`docs/adr/0058-related-items-share-one-pull-request.md`) replacing the one-issue rule of superseded ADR `0013` without amending ADR `0013`.
- Update `AGENTS.md`, `src/devops_cli/templates/AGENTS.md.j2`, `CONTEXT.md`, `CONTRIBUTING.md`, `src/devops_cli/commands/pr.py` docstring, `src/devops_cli/config/constants.py`, generated docs, and MCP tool snapshots.

## Capabilities
- `pr-grounding`: Grounding allows one pull request into the default branch to close one or more open roadmap items of its repository and archive each item's change folder.

## Impact
- Multi-item pull requests (`Closes #A`, `Closes #B`) pass grounding when every closed issue is an open roadmap Item of the repository and its OpenSpec change is archived.
- Single-item pull requests keep identical validation behavior and error messages.

## Feasibility
Confirmed in `src/devops_cli/roadmap/grounding.py`, `src/devops_cli/github/merge_readiness.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/commands/pr.py`, and `docs/adr/0013-releases-use-release-please-as-it-ships-and-agents-stay-out.md` (which already holds `status: superseded` with `superseded-by: ["0050"]`).

## Existing Tool Considered
The alternatives check of 2026-12-05 (`devops roadmap alternatives`, verdict `none`) found no open tool that validates roadmap item grounding, OpenSpec archival per closed item, or cross-repository closing references. Danger supports custom PR scripts without roadmap item/OpenSpec grounding semantics. Keeping the rules in `src/devops_cli/roadmap/grounding.py` costs about 120,000 tokens and ~2 days compared with building and maintaining equivalent adapter glue around a generic PR linter.
