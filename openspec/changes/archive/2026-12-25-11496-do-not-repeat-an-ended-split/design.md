# Design

## Decisions

- **The parts on record decide.** `split.parts` stays after a split. An item that has it and is no tracker has only closed parts. No new mark is necessary.
- **No change of the item starts a new split.** The check of the plan gives each criterion of the item to a part. So a second plan holds the delivered criteria too, and it files that work again. A new criterion is a new issue.
- **A person starts a second split with `--item`.** The option names an item in place of the selection from the queue, so the scheduled run never uses it. The new split starts with no part of the old one, because the indexes of two plans do not name the same work.
- **A half split item goes first.** With a plan that the run can read and a part of it, the run ends that split (#11491). A stop between the last create and the last record leaves the plan there, so the next run ends the split before the item shows `parts_closed`.
- **A plan that no run can read gives no new plan.** It can be damaged, or an outside account opened the item. The closed parts are delivered work here too. The line of the output tells the person to look for a criterion that no part covers.
- **The run reports the item.** The line shows a person that the item waits for a decision.

## Rejected alternatives

- **Split again when the text changed.** Rejected: the usual edit after the parts close is the tick of a criterion. The premise step corrects the Dependencies section, and the task job writes its update section, both with no person. Each edit would file all parts again.
- **A hash that ignores the state of a checkbox.** Rejected: a person also writes evidence into a ticked line, and the two jobs above change other text.
- **The input hash.** Rejected: it covers the labels and the marks of the jobs, which is the defect.
- **Remove `needs-split` at the end.** Rejected: a recorded stop for the size is a cause too, and it stays in the record.
- **Close the parent in the job.** Rejected: a part can close as not planned, and its criterion is then not delivered. A person decides that. The report names the item.

## Limits

- An item that an older version left half split looks like an ended one. The output asks the person to look for missing criteria in each case.
- When a split stopped before its first record and no run can read its plan, no part is on record. After the close of that part, a run plans the item again and files all parts.
