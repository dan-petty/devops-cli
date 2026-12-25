# Design

## Decisions

- **The sweep gives no fact `pull_open`.** The sweep already leaves out each item in In Progress or In Review whose pull request is open. So `pull_open` was true only for a Ready or Planned item, which is the wrong case.
- **The open pull request of a staged item is no work on the item.** It is the plan draft that the stage job opened. A Job that takes the item sets In Progress itself, and so do `devops pr create`, the runner Job and a claim (`pull_status.py`, `steps/open.py`, `claim.py`).
- **The row `watch` keeps its fact.** It writes the Status only after a pull request of the item closed or merged, and it then reads whether another one is open.

## Rejected alternatives

- **Give `pull_open` when the open pull request is not the recorded plan pull request.** Rejected: each writer of such a pull request sets the Status at its creation, so the sweep needs no second rule. Before #8937, the sweep read no pull request for these items.
- **Let the implement job take an In Progress item with no Job.** Rejected: an agent or a person can work on it.
- **Turn the items back that lost Ready before the release.** Rejected: no fact tells such an item from an item whose implement Job ended at its draft. There are few of them, and the merge of a plan frees each one.
