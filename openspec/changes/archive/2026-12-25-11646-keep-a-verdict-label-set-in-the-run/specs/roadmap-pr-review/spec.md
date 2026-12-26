# roadmap-pr-review Specification Delta

## MODIFIED Requirements

### Requirement: The step writes one verdict and its next action
With `--confirm` in mode `on`, the step SHALL read the head and labels again, post its COMMENT reviews, set its verdict label, and record the verdict before it changes the draft state. It SHALL keep another verdict label set after its first read, and then only review and record. Mergeable SHALL mark a draft ready with the judged head; needs fix and issue changed SHALL make a draft again of a pull request that a bot marked ready. A discard of the model alone SHALL only label and review.

#### Scenario: Mergeable marks the draft ready
- **WHEN** the verdict of a draft delivery is mergeable
- **THEN** the step labels it `verdict/mergeable`, removes its other own verdict labels, posts its COMMENT reviews, marks it ready, records `stage.ready` for a plan, and counts no failed round

#### Scenario: A ready pull request that needs a fix becomes a draft
- **WHEN** the verdict of a pull request that a bot marked ready for review is needs fix or issue changed
- **THEN** the step makes it a draft again with the judged head

#### Scenario: A discarded delivery returns its item
- **WHEN** the verdict of a delivery is a discard implementation of a rule
- **THEN** the step deletes its branch with a lease on the judged head, then closes the pull request, and the item is New with no `implement.pr`

#### Scenario: A moved head writes nothing
- **WHEN** the head moves between the read and the first write
- **THEN** the step returns `skipped` and writes no review, no label and no mark

#### Scenario: A discard of the model alone closes nothing
- **WHEN** the model alone gives a discard
- **THEN** the step labels the pull request and reviews that an agent decides the discard and a second agent checks the choice, and closes nothing, deletes no branch and needs no withdraw

#### Scenario: The ready mark of a person stays
- **WHEN** a person marked the pull request ready and the verdict is needs fix
- **THEN** the pull request stays ready, and the action says that a person marked it ready

#### Scenario: Another verdict label set during the run
- **WHEN** the phase `prepare` reads `verdict/mergeable` on a delivery draft, a person replaces it with `verdict/fix-implementation`, and the reviews give mergeable
- **THEN** the phase `publish` posts its reviews and records the verdict, the pull request keeps `verdict/fix-implementation` and stays a draft, and the report names that label

#### Scenario: Another verdict label set during a run that discards
- **WHEN** a person sets `verdict/fix-implementation` after the phase `prepare`, and a rule gives a discard
- **THEN** the phase `publish` deletes no branch, closes no pull request, returns no item, and the label stays

#### Scenario: No verdict label set during the run
- **WHEN** the verdict label is the same in both reads, or it was taken off, and the reviews give mergeable
- **THEN** the pull request holds only `verdict/mergeable`, and the step marks the draft ready
