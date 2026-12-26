# Proposal: #11492

## Why

The check of the split plan accepts a part title with no known type, such as `Split the parser` (#11492). The split then files the part with no `type/*` label, because only the title gives that label. The Service then has an item whose kind of work no label names.

The issue names two more faults of a part title or of a stopped split. #11491 corrected them before this change: a title that intake refuses fails the check of the plan, and a half split item stays a candidate while its parts are open.

## What Changes

- The check of the split plan refuses a part whose title gives no `type/*` label, so the model gets the one repair call. The fault names the known types.
- A test holds the summary limit of the prompt at `SUMMARY_MAX_CHARS`.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-split`: the checks of a part title.

## Impact

- Source: `src/devops_cli/roadmap/split/split.py`.
- A plan that an earlier run recorded is not checked again, so a run can still end a split that began with such a title.

## Feasibility

**Premise verdict:** holds for the type. On the base, a reply with the title `Split the parser` or `hotfix(cli): split the parser` files 3 parts with one model call. A reply with a summary of 65 characters, or with a `task` title with the scope `cli`, already gets the repair call and files no part before it.

## Existing Tool Considered

No tool applies: `requested_labels` in `src/devops_cli/roadmap/title_labels.py` already gives the label that `_file_part` uses, and the check calls it. The cost is about 40k tokens and 1 hour with the checks.
