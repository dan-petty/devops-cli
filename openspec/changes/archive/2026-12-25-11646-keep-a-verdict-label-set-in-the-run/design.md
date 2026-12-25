# Design: #11646

## Decisions
- A change is a difference between the verdict labels of the first read and those of the second read. A label that is not a verdict label is no change.
- A label that was taken off, with no other set, is no choice of a verdict. The review writes its label, as for a head with no verdict label.
- A label that is equal to the label of the verdict agrees with the review. The review then marks the draft ready as before.
- The class of the stop is its own. `no_change_in_fix` counts against the model in the grades, and no agent ran.
- A draft whose reviews ask for a fix, and that holds `verdict/fix-implementation`, keeps the stops of the fix rounds, also when it holds a second verdict label.

## Rejected alternatives
- Compare the label with the last review record: the record holds the verdict of the last run and cannot show a change during this run.
- Replace the label and write a comment: the review would undo the decision of a person, who can know more than the review.
