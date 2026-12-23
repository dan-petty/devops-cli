## ADDED Requirements

### Requirement: Two reviewers judge each head and neither sees the other
The step SHALL ask each reviewer in a model call of its own, with its own prompt and its own task, and SHALL put no reply of one reviewer in the request of the other. The code default of the model of `ai.tasks.review_defects` SHALL not be the model of `ai.tasks.review`. The pull request SHALL get the strongest verdict of the two: issue changed, then discard, then needs fix, then mergeable. When one call fails, the step SHALL write no verdict.

#### Scenario: One defect holds the pull request
- **WHEN** the reviewer of the issue answers mergeable and the reviewer of defects answers needs fix with a place in the diff
- **THEN** the verdict is needs fix, the step posts two COMMENT reviews, and only the second one names the defect

#### Scenario: Two clean reviews
- **WHEN** the two reviewers answer mergeable for a draft delivery
- **THEN** the verdict is mergeable and the step marks the draft ready

#### Scenario: One reply gives no verdict
- **WHEN** the verdict file of the agent phase holds the reply of one reviewer only
- **THEN** the step returns `failed` and writes no review and no label

### Requirement: Only a verdict that is not mergeable counts a round
The step SHALL raise `review.rounds` by one for a verdict other than mergeable, and SHALL leave it for mergeable.

#### Scenario: A new head after a clean review
- **WHEN** a pull request with no failed round gets the verdict mergeable on its head
- **THEN** `review.rounds` is 0

### Requirement: The reviewer of the issue gets the criteria that the diff does not name
The step SHALL give the reviewers of a delivery, in `unnamed_criteria`, each acceptance criterion of the issue whose text no Markdown file under `openspec/` and no Python file under `tests/` of the diff holds, with white space folded and case ignored. A missing text alone SHALL give no verdict. The list of a plan SHALL be empty.

#### Scenario: A criterion in other words
- **WHEN** the issue of a delivery holds two criteria, and a test file of the diff holds the text of the first only
- **THEN** the case of the reviewers names the second criterion, and no rule gives a verdict

## MODIFIED Requirements

### Requirement: The model decides only what the facts leave open
When no rule applies, the step SHALL ask two reviewers. The first, with the task `ai.tasks.review`, says whether the diff does what the plan and the issue ask. The second, with the task `ai.tasks.review_defects`, says whether the diff adds a defect. The step SHALL keep only evidence that names a file of the diff, and a discard with no such evidence SHALL become needs fix. A request over `roadmap.review.token_budget` SHALL send nothing and fail with the class `limit_reached`.

#### Scenario: A discard with no evidence becomes needs fix
- **WHEN** a reviewer answers discard and names no file of the diff
- **THEN** the verdict of that reviewer is needs fix

#### Scenario: A request over the cap sends nothing
- **WHEN** the request of the review is over `roadmap.review.token_budget`
- **THEN** the judge raises an error that names the setting and sends no model request

### Requirement: The step writes one verdict and its next action
With `--confirm` in the mode `on`, the step SHALL read the head again, post its COMMENT reviews, and set the verdict label of the kind of the pull request. Mergeable SHALL mark a draft ready with the judged head; needs fix and issue changed SHALL make a draft again of a pull request that a bot marked ready. A discard of the model alone SHALL only label and review: an agent decides the close, and a second agent checks it (`SECURITY.md`, Agent Steps).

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

### Requirement: The step guards its reviews and gives the cap to an agent
The step SHALL send no request in the mode `off`, and SHALL write nothing without `--confirm` or in `plan`. It SHALL skip a head that moved from `--head`, and an item that a live runner or stage Job holds. It SHALL stop on a pull request of a person or a claim label other than `owner/service`. It SHALL run the rules on each call and ask each reviewer once for a head and issue text. At `roadmap.review.rounds` failed rounds it SHALL leave it to an agent and a second agent.

#### Scenario: The mode off sends no request
- **WHEN** `roadmap.review.mode` is `off`
- **THEN** the step returns `skipped` and sends no request

#### Scenario: Without confirm the step plans
- **WHEN** the step runs without `--confirm`
- **THEN** it returns the verdict and the action that it would take, and writes nothing

#### Scenario: A live runner Job skips the review
- **WHEN** the record of the item names an implement Job with no recorded state
- **THEN** the step returns `skipped` with no model request and no comment

#### Scenario: The cap of verdicts leaves the pull request for an agent
- **WHEN** the pull request has 3 failed rounds
- **THEN** the step posts one comment that gives the next step to an agent and the check to a second agent, returns `capped`, and asks no model

#### Scenario: A live stage Job skips the review
- **WHEN** the record of the item names a stage Job (`stage.job`)
- **THEN** the step returns `skipped` with no model request and no comment

#### Scenario: The claim of the Service does not stop the review
- **WHEN** the item and the pull request hold `owner/service`
- **THEN** the step judges the pull request

#### Scenario: A new fact on a judged head gives a new verdict
- **WHEN** a plan that has the verdict mergeable on its head gets the label `verdict/fix-implementation`
- **THEN** the step gives needs fix with `fix-checks` and asks no model again

### Requirement: The review is a COMMENT review of the judged head and never approves
The step SHALL post a verdict of a rule as one pull request review, and a verdict of the reviewers as one review for each reviewer. Each review SHALL have the event `COMMENT` and the judged head as its commit. The step SHALL send no review with the event `APPROVE` or `REQUEST_CHANGES`, and SHALL post no second review of a rule or of one reviewer for a head and issue text that a review of the session login already names.

#### Scenario: A failed check posts a COMMENT review and no approval
- **WHEN** a check failed on the head of a delivery and the step writes the verdict
- **THEN** the step sends one `POST` to the reviews of the pull request with the event `COMMENT` and the judged head, and sends no request with the event `APPROVE`

#### Scenario: A repeated head posts no second review
- **WHEN** the reviews of the pull request hold a review of the session login with the marker of the first reviewer, the judged head and the issue text
- **THEN** the step posts the review of the second reviewer only

## REMOVED Requirements

### Requirement: A criterion with no plan entry, spec or test needs a fix
**Reason**: The rule needed the full text of a criterion in the diff, so it refused deliveries that did the work in other words.
**Migration**: The reviewer of the issue gets the same list as data and decides.
