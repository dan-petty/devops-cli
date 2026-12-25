# Do not split an item again after its parts are closed

## Why

`devops roadmap split` does not ask whether a split of the item ended (#11496). An item is a tracker only while it has an open sub-issue. When its last part closes and it still holds its cause, the next run takes it again:

- It sends a model request at each run, every 6 hours, with no end. It files each part of the new plan whose index the old plan did not have.
- The input hash covers the labels and the marks of the jobs. When one of them changed, the run files all parts of the new plan, so the delivered work is there a second time.
- The run takes the lowest numbers first and stops after 2 items. So 2 such items keep all later items out.

Nothing removes the cause, and no job closes such an item.

## What Changes

- An item with `split.parts` on record and no open part is reported as `skipped` with the reason `parts_closed`. It costs no model request and takes no place in the bounds. A half split item is no such item: #11491 ends it.
- No change of the item starts a new split. `--item` splits it again, with no part of the old split.
- The output names the 3 ways on: close the item, file a missing criterion, or split again.

It fits one pull request with #11491, because only the mark `split.plan` of that change tells a half split item.

## Capabilities

### Modified Capabilities

- `roadmap-split`: the trigger, and when an item is split again.

## Impact

- The split makes no new write and has no new record key.
- `devops roadmap split --item <n>` ignores the parts on record. It still needs a cause of the item.
- A person closes an item that the run reports as `parts_closed`.

## Feasibility

- **The defect:** `test_an_item_whose_parts_are_closed_is_not_split_again` closes all parts and runs again. With #11491 and without this change (seen at 4203d05c2), an unchanged item gets a second model request, and an item with a new `status/ready` label gets 3 more parts.
- **The later items:** `test_items_whose_parts_are_closed_keep_no_later_item_out` holds 2 such items and 1 due item. Without this change the run stops before the due item.
- **An edit of the text:** 3 cases of the same test tick a box, add evidence to a ticked box and change a criterion. With a rule that compares a hash of the text, each of them files 3 parts again.
- **What the decision record says:** ADR 0021 names the input hash as the idempotency key of the split. It does not say what counts after the parts exist. The body of an accepted record does not change, so `docs/roadmap/jobs.md` holds the rule, and one dated line in the `Status History` of the record names the fact that is out of date.

## Existing Tool Considered

The change builds no tool. The record of the item already names the parts.
