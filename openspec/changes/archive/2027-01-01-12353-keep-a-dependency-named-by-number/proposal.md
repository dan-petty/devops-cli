# Proposal

## Why

Issue #12353: an issue can say "Start this item after #N" in its section "Dependencies". When the model leaves this number out of its proposal, refine does not add it. The review of the proposal then refuses the plan, because the issue names the dependency.

In the logs of refine of the 36 hours before 2027-01-01 00:30 UTC, 4 of 24 refusals have this cause. #12259 was refused in three of three tries and ended as failed. #12285 lost one try.

The parser `body_dependencies` already reads the number. Stage uses it and holds the item back, so refine set an item to Ready that stage did not take. Refine also keeps an issue that the body names by its quoted title (#4803) and a reference of another repository (#6519). Only the plain `#N` was lost.

## What Changes

- `validate_proposal` adds each number that `body_dependencies` reads from the text of a person to the dependencies of the proposal. The numbers of the model come first, and each number stands one time.
- The section that refine wrote in an earlier round does not count. So a dependency that only the model named does not stay when a new proposal drops it.
- A number that names no Item of the repository is left out, as before.
- A reply does not remove a dependency that the body names. A person edits the body, or the issue closes. The comment of refine on a blocked item now says this.
- `CONST_ROADMAP_REFINE_RULES_SINCE` moves to 2027-01-01, so each item that failed under the older rule, such as #12259, gets one new round.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-refine/waits`: the requirement "An issue reference under Dependencies names a blocker", and the scenario "Reply removes the last edge" of the requirement "A dependency cycle gives a person step that names it".
- `roadmap-refine/comments`: the requirement "A refine comment is one event line", the text for an open dependency.

## Impact

- `src/devops_cli/roadmap/refine/refine.py`: `validate_proposal`.
- `src/devops_cli/lang/en/messages.py`: the comment of refine on a blocked item.
- `src/devops_cli/config/constants.py`: the version of the rules of refine.
- `docs/roadmap/refine.md`.
- An item that names an open issue as `#N` gets the next step `blocked` in its first round. Before, it got a refusal or the Status Ready.

## Feasibility

**Premise verdict:** holds

- `body_dependencies` gives 12252 for the body of #12259 and 12261 for the body of #12285.
- Without the change, the two new cases of `test_an_issue_that_the_body_names_by_its_number_is_a_dependency` fail.
- `test_quoted_text_that_is_no_title_and_an_item_with_a_number_ask_for_nothing` expected the step `ready` for an item that names an open issue as `#N`. This is the same defect, so the test now expects `blocked`.

## Existing Tool Considered

`body_dependencies` of `refine.py` reads the section. The change uses it and adds no parser.
