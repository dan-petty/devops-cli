# Design

## Decisions

- **The recorded plan pull request is no work on the item.** The stage job opens this draft, and the item then waits for its implement Job on the same branch. `recorded_plan` gives the number and the branch of the plan, and `RecordedPlan.is_pull` compares both, as the other rows do.
- **Each other open pull request still counts.** A person can open a pull request with git only. The Service then sees no Status write and no claim, and the sweep then keeps the implement job away from this item.
- **The rule holds for Ready and Planned only.** The implement Job ends at the draft of the plan branch. So for an item in In Progress or In Review, the recorded pull request holds the delivery, and the item keeps its Status while it is open.

- **The record as it is now decides.** The sweep lists the items before it reads the open pull requests. The stage job can open and record its draft between these two reads. So before the sweep counts an open pull request of a Ready or Planned item, it reads the issue again.

## Rejected alternatives

- **Count no open pull request for a Ready or Planned item.** Rejected: a Job can then start next to a pull request that a person opened by hand.
- **Let the implement job take an In Progress item with no Job.** Rejected: an agent or a person can work on it.
- **Turn the items back that lost Ready before the release.** Rejected: there are few of them, and the merge of its plan frees each one. A rule for them is of no use after that.

## Risks / Trade-offs

- The sweep reads the open pull requests only when an item in In Progress or In Review has no owner and no Job. With no such item, it does not see a pull request that a person opened by hand. This is the same as before.
