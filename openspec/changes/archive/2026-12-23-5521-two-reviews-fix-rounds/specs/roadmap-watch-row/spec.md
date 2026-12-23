## ADDED Requirements

### Requirement: The reviews of a head decide its ready mark
In mode `on` of `roadmap.review.mode`, the watch row SHALL mark an unclaimed pull request of the App ready only when `review.key` names its head and `verdict/mergeable` is its only verdict label.

#### Scenario: A green draft with no review
- **WHEN** a green delivery draft of the App has no `review.key`
- **THEN** `WatchRoundResult.review_due` holds it, and the row does not mark it ready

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

## MODIFIED Requirements

### Requirement: Watch computes and reports review-due bot pull requests

`review_due(state)` SHALL return `True` for an open bot pull request, a draft or not, whose `verdict(state)` is `PRVerdict.READY` and whose head no review judged. It SHALL return `False` when a live unit, a stop, an owner label or a verdict label with no review holds it, or when no round is left. `watch_round` SHALL report each due pull number in `WatchRoundResult.review_due`, but not a plan that `due_jobs` gives to `implement`.

#### Scenario: Pure predicate and watch round identify due reviews while holding mergeable and fix-implementation PRs

- **WHEN** `review_due` evaluates green bot pull requests that are ready, draft, judged on this head, judged on an earlier head, labeled with no judged head, claimed, stopped and with no round left
- **THEN** `review_due` returns `True` only for the ready one, the draft and the ones judged on an earlier head
