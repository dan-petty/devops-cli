# Proposal: #11554

## Why

A list item of a Dependencies section can name an issue by its number and give the title beside it. `_quoted_titles` in `src/devops_cli/roadmap/refine/refine.py` skips the quoted text of such a list item, but it finds the number of this repository (`#N`) only (#11554). A list item that names an issue as `owner/name#N` still gives its quoted text as a title of this repository:

- No issue of this repository has the title: the round fails with the check `dependencies`. The error asks for `#<number>`, which the list item cannot give, because the issue is in another repository.
- An issue of this repository has the same title: the item also waits for that issue.

## What Changes

- A list item or a paragraph that names an issue as `owner/name#N` gives no quoted title, as one that names `#N` does.

## Capabilities

- `roadmap-refine/waits`: a new requirement for a title beside a reference of another repository.

## Impact

Refine, stage, implement, the task job, the tracker reads and the count of stalled items read `title_dependencies`, so one change corrects each of them. The change fits one pull request.

## Feasibility

On the base, `title_dependencies` returns the title of `- owner/name#7 "feat(infra): the node".` as `unmatched`, and nothing for the same list item with `#7`. The new tests fail on the base in each case, also in a full refine round.

## Existing Tool Considered

No tool applies: the rule reads the Dependencies section of this project. The change replaces one helper by a call of `_is_reference`, which `body_dependencies` uses for the same words. The cost is about 30k tokens and 1 hour with the checks.
