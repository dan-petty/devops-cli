## ADDED Requirements

### Requirement: A criterion with no plan entry, spec or test needs a fix
The step SHALL give needs fix to a delivery when an acceptance criterion of the issue has no file in the diff that names it: a Markdown file under `openspec/` or a Python file under `tests/` whose text, with white space folded and case ignored, holds the text of the criterion. The step SHALL name each unmapped criterion in the evidence, and SHALL not run this rule for a plan.

#### Scenario: A criterion that no file of the diff names
- **WHEN** the issue of a delivery holds two acceptance criteria and the diff changes a test file that holds the text of the first and no file that holds the text of the second
- **THEN** the verdict is needs fix, the evidence names the second criterion, and the model gets no request

#### Scenario: Each criterion is named
- **WHEN** each acceptance criterion of the issue of a delivery is in the `tasks.md` or in a test file that the diff changes
- **THEN** the criterion rule gives no verdict and the other rules and the model decide

#### Scenario: A plan is not checked
- **WHEN** the pull request is a plan and its issue holds an acceptance criterion that no file of the diff names
- **THEN** the criterion rule gives no verdict

### Requirement: The review is a COMMENT review of the judged head and never approves
The step SHALL post its verdict as one pull request review with the event `COMMENT` and the judged head as its commit. The step SHALL send no review with the event `APPROVE` or `REQUEST_CHANGES`, and SHALL post no second review for a head and issue text that a review of the session login already names.

#### Scenario: A failed check posts a COMMENT review and no approval
- **WHEN** a check failed on the head of a delivery and the step writes the verdict
- **THEN** the step sends one `POST` to the reviews of the pull request with the event `COMMENT` and the judged head, and sends no request with the event `APPROVE`

#### Scenario: A repeated head posts no second review
- **WHEN** the reviews of the pull request hold a review of the session login with the marker of the judged head and issue text
- **THEN** the step posts no second review

## MODIFIED Requirements

### Requirement: The step writes one verdict and its next action
With `--confirm` in the mode `on`, the step SHALL read the head again, post one COMMENT review with the verdict, reason and evidence, and set the verdict label of the kind of the pull request. Mergeable SHALL mark a draft ready with the judged head; needs fix and issue changed SHALL make a draft again of a pull request that a bot marked ready. A discard of the model alone SHALL only label and review: an agent decides the close, and a second agent checks it (`SECURITY.md`, Agent Steps).

#### Scenario: Mergeable marks the draft ready
- **WHEN** the verdict of a draft delivery is mergeable
- **THEN** the step labels it `verdict/mergeable`, removes its other own verdict labels, posts a COMMENT review, marks it ready, and counts one verdict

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

### Requirement: A discard of a rule writes its verdict on the issue
A discard of a rule SHALL write the verdict, its reason and its evidence in the return comment on the issue, which the jobs and refine read. After that comment, the step SHALL post a comment on the pull request with the line "The review discarded this pull request. The verdict is on #<issue>: <url>." and the page of the return comment. A call that ends a discard on the closed pull request SHALL post no comment.

#### Scenario: A discarded delivery
- **WHEN** the verdict of a delivery is a discard implementation of a rule with a reason and one line of evidence
- **THEN** the return comment on the issue holds the reason and the evidence, and the comment of the step on the pull request holds the page of that comment and not the reason
