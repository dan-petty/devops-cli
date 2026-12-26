# Proposal: #11646

## Why
The review Job reads the labels of a pull request in its phase `prepare` and writes the verdict label minutes later, in `publish`, from the labels of that first read (#11646). When a person or another agent changes the verdict label between the two phases, three things go wrong:

- The review writes no label, or it fails on a label that is not there, and its report names a label that the pull request does not hold.
- The review marks the draft ready against the label of the person.
- The watch row stops the item with the class `no_change_in_fix` and a text that is not true.

## What Changes
- `write_verdict` uses the labels of its second read of the pull request.
- When another verdict label was set after the first read, the review posts its reviews and its record and keeps that label. It does not mark the draft ready, make a draft again or discard. The report and the log name the label that the pull request holds.
- When the verdict label of a draft is not the label of the recorded verdict of its head, the stop of the watch row has the new class `verdict_mismatch`, with the action `wait`, and a text of its own. The text names the label and the verdict, and says what to do.

The change fits one pull request.

## Capabilities
- `roadmap-pr-review`: the step writes one verdict and its next action.
- `roadmap-watch-row`: a stop for a label that is not the recorded verdict.
- `roadmap-failure-taxonomy`: the class `verdict_mismatch`. The two lists of the classes also get `network`, `unschedulable` and `job_start_failed`, which the code has and the lists did not name.

## Impact
A review with no change of the label gives the same result as before. `devops_cli_service_implement_failures_total` can have one more value of the label `class`. No alert rule and no dashboard selects the class of this stop by name.

## Existing Tool Considered
No tool covers this: the race is between two phases of the review step of this project. The step already reads the pull request a second time (`get_pull_status`), and that answer holds the labels, so the change adds no request.
