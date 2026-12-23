## ADDED Requirements

### Requirement: The reviews of a head decide its ready mark
In mode `on` of `roadmap.review.mode`, the watch row SHALL mark an unclaimed pull request of the App ready only when `review.key` names its head and `verdict/mergeable` is its only verdict label.

#### Scenario: A green draft with no review
- **WHEN** a green delivery draft of the App has no `review.key`
- **THEN** `WatchRoundResult.review_due` holds it, and the row does not mark it ready

#### Scenario: A plan of another author
- **WHEN** a green plan pull request in the mode `on` has an author that is not the App
- **THEN** the row starts no review Job for it in any round

### Requirement: A head whose reviews ask for a fix gets a fix unit or stops
For a green head whose reviews ask for a fix, the watch row SHALL start a fix-checks Job with the check `roadmap review`. The row SHALL stop the item of a draft instead when no unit can repair it: that unit ended with no repair, `roadmap.fix_checks.mode` is not `on`, `roadmap.review.rounds` failed rounds are spent, or the verdict is a discard or issue changed. The stop SHALL clear `review.rounds`, so a retry of a person starts the rounds again.

#### Scenario: A head that needs a fix
- **WHEN** the reviews of the head of a green draft gave needs fix and one failed round is counted
- **THEN** the row starts one fix unit with the check `roadmap review`

#### Scenario: No round is left
- **WHEN** the reviews of the head of a green draft gave needs fix and 3 failed rounds are counted
- **THEN** the item is Blocked with one stop comment that names the reviews, and the row starts no fix unit

#### Scenario: The verdict issue changed
- **WHEN** a green draft holds `verdict/issue-changed` from the reviews of its head
- **THEN** the step `stop` is due and no fix unit starts

### Requirement: A head stops its item once for its reviews
The row SHALL stop an item once for a head (`review.stopped`), and only while the item holds the pull request as its plan or its delivery. After the stop is cleared, the head SHALL get new reviews when the implement Job ended at the draft again, or at once for a plan.

#### Scenario: A person answers the stop
- **WHEN** a person returns the item of a delivery, or asks for a retry whose implement Job did not start
- **THEN** the row does not stop the item again and starts no review of that head

#### Scenario: A person clears the stop of a plan
- **WHEN** a person returns the item of a plan or clears its stop, and the plan pull request stays open
- **THEN** the head gets new reviews, and they can stop the item once more

### Requirement: A head is judged when the record and a label say so
In the mode `on`, a head SHALL count as judged only when `review.key` names it and a verdict label is on the pull request. In the mode `plan`, a verdict label with no review SHALL also hold the review.

#### Scenario: A label with no record
- **WHEN** a green draft holds `verdict/mergeable` and its `review.key` is empty in the mode `on`
- **THEN** its reviews are due, and the row does not mark it ready

### Requirement: A review Job with no verdict gets a limited number of others
The watch row SHALL count the review Jobs of a head in `review.tries`. It SHALL start the next Job, with a name of its own, 3600 seconds after the start of a Job that gave no verdict. After 3 Jobs with no verdict, it SHALL stop the item of a draft with a comment that says that the draft has no review.

#### Scenario: Three review Jobs give no verdict
- **WHEN** three review Jobs of the head of a green draft end with no verdict
- **THEN** the item is Blocked with one stop comment of the class `provider`, and the row starts no fourth Job

## MODIFIED Requirements

### Requirement: Watch computes and reports review-due bot pull requests

`review_due(state)` SHALL return `True` for an open bot pull request, a draft or not, whose `verdict(state)` is `PRVerdict.READY` and whose head no review judged. It SHALL return `False` when a live unit, a stop or an owner label holds it. `watch_round` SHALL report each due pull number in `WatchRoundResult.review_due`, but not a plan draft that was never ready and that `due_jobs` gives to `implement`.

#### Scenario: Pure predicate and watch round identify due reviews while holding mergeable and fix-implementation PRs

- **WHEN** `review_due` evaluates green bot pull requests that are ready, draft, judged on this head, judged on an earlier head, labeled with no judged head in the mode `plan`, claimed and stopped
- **THEN** `review_due` returns `True` only for the ready one, the draft and the ones judged on an earlier head
