# Design

## Decisions

- **The plan is the mark of a split that has not ended.** `split.plan` is there from before the first create until after the comment. So one key answers two questions: whether a split must go on, and with which parts. A second model call can give other parts, so a resume never asks the model.
- **A part decides, not the record alone.** The record can miss a part, so the run also reads the listing for the markers. With at least one part, the plan is final: a removed label, a changed text or a milestone does not leave the other parts out. With no part, the usual trigger decides, and a changed input hash gives a new plan. A claim, a start or a declined split id stops a resume too.
- **The marker holds the parent, the index and the first 12 characters of the input hash.** The hash keeps a part of an earlier plan of the same item apart. A closed part counts, so a part that somebody finished is not filed again.
- **The marker is the first line of the body.** The jobs that write a block into an issue put it after the text of the issue, so the marker stays first. A body that holds the marker at another place is a report that quotes it. If such an issue counted as the part, the criteria of the part would belong to no issue.
- **Only trusted authors count.** The repository is public. An outside account can copy a marker into an issue, or write a plan into the record of its own issue. `is_trusted` refuses both. So no run ends a stopped split of an item that an outside account opened. After its parts close, a run reports the item as `parts_closed` when a part is on record. With no part on record, it makes a new plan and files all its parts.
- **The link needs a fresh read.** The held listing can be older than the link, and GitHub refuses a second link.
- **The run raises for a failed write.** `raise_for_failed_placements` is the check of intake for this case. The next run links the same issue.

## Rejected alternatives

- **Record each part before its link.** Rejected: the stop between the create and the record stays.
- **Find a part by its title.** Rejected: the retitle step and a person change titles.
- **Ask the model again for the missing criteria.** Rejected: a plan needs at least 2 parts, and one criterion can be missing.
- **Keep the plan after the split ends.** Rejected: the mark would not tell a stop before the comment from the end.

## Items that are half split now

An item that an older version left half split has no `split.plan`, so this change does not end it. While a part is open, the item is a tracker and no run takes it. A person or an agent must file the missing criteria through intake and remove `needs-split`. The change folder of #11496 says what a run does after the parts close. On 2026-12-25 the public issue search of dan-petty/devops-cli found no issue with the label `needs-split` and no split comment. Nobody searched the private repositories.

## Two runs at one time

No lock keeps two runs of one repository apart. WorkflowTemplate `roadmap-split` holds the mutex `split`, and its CronWorkflow forbids a second run, so only a manual `devops roadmap split` can run beside a scheduled one. Two runs that both select an item before its first part exists file two sets of parts, before and after this change. This change adds one case: a run that starts while another one files the parts of an item takes the item as half split and files the missing parts too. Before, the item was a tracker, and the second run skipped it. The record lock cannot hold a whole split, because each write of a mark takes it, and a lock with a key of its own needs a new right in `ROADMAP_STATE_VALKEY_ACL_TEMPLATE`.
