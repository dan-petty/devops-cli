## ADDED Requirements

### Requirement: The reviewer of defects of a delivery reads the clone in two runs
For a delivery, the phase `agent` SHALL ask the reviewer of defects in two runs with the prompt `roadmap_review_delivery.md` and the tools `search_code`, `list_files` and `read_file`, which read the clone at the judged head and write nothing. No run SHALL get the reply of another. The prompt SHALL ask for each defect that needs a fix before the merge. The reviewer of the issue SHALL read the diff only.

#### Scenario: The runs read the judged head
- **WHEN** the work tree of the clone holds another text than the judged head and a run reads the file
- **THEN** the tool gives the text of the judged head, and the run gets the three read tools and no other tool

#### Scenario: No run sees the reply of another
- **WHEN** the phase `agent` reviews a delivery
- **THEN** the two runs get the same request, and it holds no reply of a reviewer

### Requirement: One reply holds the defects of the two runs
The reviewer of defects SHALL have one reply with the strongest verdict of its two runs, and with the reasons and the evidence of each run that does not answer mergeable. The evidence SHALL take turns between the runs up to 10 places. A discard with no evidence in the diff SHALL count as needs fix before the replies are joined. The reason of a run with no evidence SHALL be one line of the evidence.

#### Scenario: Each run names ten places
- **WHEN** each of the two runs answers needs fix with ten places, and the confirm run confirms them as blocking
- **THEN** the review for defects names the first five places of each run and the reason of both

#### Scenario: One run finds a defect
- **WHEN** one run answers mergeable and the other one answers needs fix, and the confirm run confirms its statement
- **THEN** the verdict is needs fix and the review for defects names the defect

#### Scenario: One run gives no place
- **WHEN** one run asks for a fix with a reason and no place, the other one names two places, and the confirm run calls only these two false
- **THEN** the verdict is needs fix, and the review for defects names the reason of the first run

#### Scenario: A discard does not use the evidence of the other run
- **WHEN** one run answers discard with no place in the diff and the other one answers needs fix with a place
- **THEN** the verdict is needs fix

## MODIFIED Requirements

### Requirement: The model decides only what the facts leave open
When no rule applies, the step SHALL ask two reviewers. The first (`ai.tasks.review`) says whether the diff does what the plan and the issue ask. The second (`ai.tasks.review_defects`) says whether the diff adds a defect. The step SHALL keep only evidence that names a file of the diff, and a discard with no such evidence SHALL become needs fix. A confirm run decides needs fix. A request over `roadmap.review.token_budget` SHALL send nothing and fail with the class `limit_reached`.

#### Scenario: A discard with no evidence becomes needs fix
- **WHEN** a reviewer of a delivery answers discard and names no file of the diff
- **THEN** the verdict of that reviewer is needs fix

#### Scenario: A request over the cap sends nothing
- **WHEN** the request of the review is over `roadmap.review.token_budget`
- **THEN** the judge raises an error that names the setting and sends no model request

### Requirement: Two reviewers judge each head and neither sees the other
The step SHALL ask each reviewer in model calls of its own, with its own prompt and its own task, and SHALL put no reply of one reviewer in the request of the other. The code default of each of the two tasks SHALL set a `reasoning_effort`. The pull request SHALL get the strongest verdict of the two: issue changed, then discard, then needs fix, then mergeable. When one call or one run with read tools fails, the step SHALL write no verdict.

#### Scenario: One defect holds the pull request
- **WHEN** the reviewer of the issue answers mergeable for a delivery and the reviewer of defects answers needs fix with a place in the diff
- **THEN** the verdict is needs fix, the step posts two COMMENT reviews, and only the second one names the defect

#### Scenario: Two clean reviews
- **WHEN** the two reviewers answer mergeable for a draft delivery
- **THEN** the verdict is mergeable and the step marks the draft ready

#### Scenario: One reply gives no verdict
- **WHEN** the verdict file of the agent phase holds the reply of one reviewer only
- **THEN** the step returns `failed` and writes no review and no label

### Requirement: A search with read tools finds the texts that a plan leaves opposite
For a plan, the phase `agent` SHALL make one search after the two reviewers, with the prompt `roadmap_review_search.md` and the task `ai.tasks.review_defects`. The search SHALL hold only the tools `search_code`, `list_files` and `read_file`, which read the clone at the judged head and write nothing. Each claim of the search that is blocking and does not hold SHALL join the statements of the review for defects. A pull request with code SHALL get no search.

#### Scenario: The search reads the head of a plan
- **WHEN** the work tree of the clone holds another text than the judged head and the search of a plan reads the file
- **THEN** the tool gives the text of the judged head, and the search gets the tools `search_code`, `list_files` and `read_file` and no other tool

#### Scenario: A small claim is no statement
- **WHEN** the two reviewers answer mergeable for a plan, and each claim of the search is small or holds
- **THEN** the phase makes no confirm run and the verdict is mergeable

#### Scenario: A delivery gets the two reviewers only
- **WHEN** the phase `agent` reviews a delivery and no reviewer asks for a fix
- **THEN** it makes the two runs of the reviewer of defects and no other run with tools

### Requirement: A confirm run decides each needs fix
When a review asks for a fix, the phase `agent` SHALL give each statement, with an id, to one confirm run with read tools and the prompt of the kind (plan or delivery). A review SHALL keep needs fix unless the run calls each of its statements false or small. The run SHALL get one more turn for ids with no answer. A statement that still has none SHALL stay, and an unknown id SHALL count for nothing. An issue changed and a discard with evidence in the diff SHALL stand.

#### Scenario: False and small statements do not stop the plan
- **WHEN** the confirm run answers false or small for each statement of the reviews of a plan
- **THEN** the verdict is mergeable

#### Scenario: A statement with no answer stays
- **WHEN** the confirm run gives no answer for one statement and one answer for an unknown id, also after one more turn
- **THEN** the review of that statement keeps needs fix and names the statement

#### Scenario: The second turn gives only the missing answer
- **WHEN** the first reply of the confirm run answers false for one of two statements, and the reply of the one more turn answers false only for the other
- **THEN** both answers count, and the verdict is mergeable

#### Scenario: A discard stands
- **WHEN** the reviewer of defects answers discard with evidence in the diff and the confirm run confirms a claim of the search
- **THEN** the verdict is discard, and the review for defects also names the claim

#### Scenario: False and small statements do not stop a delivery
- **WHEN** the confirm run answers false or small for each statement of the reviews of a delivery
- **THEN** the verdict is mergeable

#### Scenario: The statements of both reviewers of a delivery
- **WHEN** the reviewer of the issue and one run of the reviewer of defects ask for a fix of a delivery
- **THEN** one confirm run gets the statements of both, and only the ones that it does not call false or small stay

### Requirement: A review names the statements that the confirm run decided
A review that keeps needs fix SHALL name only the statements that stay, each one at a file of the diff with its place and its effect. It SHALL keep the reason of the reviewer when a statement of the reviewer stays. A review that becomes mergeable SHALL name the statements that were not confirmed, each one with the answer false or small. A review names at most 10 statements.

#### Scenario: A confirmed claim stops the plan
- **WHEN** the two reviewers answer mergeable for a plan, the search gives one blocking claim that does not hold, and the confirm run confirms it as blocking
- **THEN** the verdict is needs fix, and the review for defects names a file of the plan, the claim, its place and its effect

#### Scenario: A mergeable review names what was not confirmed
- **WHEN** the confirm run answers false for the statement of one reviewer and small for a claim of the search
- **THEN** the review of that reviewer names the statement with `false`, and the review for defects names the claim with `small`

### Requirement: Each run with read tools of a review has a budget
The search, each run of the reviewer of defects of a delivery and the confirm run SHALL each stop at 60 model requests, 120 tool calls or `roadmap.review.token_budget` tokens. In the trials, the median search used 3.1 million input tokens and 375 seconds, and the median run of the reviewer of defects used 2.0 million and 248 seconds.

#### Scenario: A run goes over its budget
- **WHEN** the search, a run of the reviewer of defects or the confirm run uses all its requests or tokens and gives no reply
- **THEN** the verdict file holds the status `limit_reached`, and the step writes no review and no label

### Requirement: A run with read tools that fails gives no verdict
A run with read tools that ends with an error SHALL give a failed review with the class that `failure_class_of` gives for the error, and never mergeable. The same result SHALL come when the clone does not hold the judged head. A run that stops at its budget has the status `limit_reached`.

#### Scenario: A run ends with an error
- **WHEN** the gateway gives an error to the search of a plan, to one of the two runs of the reviewer of defects of a delivery, or to a confirm run
- **THEN** the verdict file holds the status `failed` and no reply, and the step writes no review and no label

#### Scenario: The clone does not hold the head
- **WHEN** git cannot read the judged head in the clone
- **THEN** the phase makes no run with read tools and the review fails

## RENAMED Requirements

- FROM: `### Requirement: A confirm run decides each needs fix of a plan`
- TO: `### Requirement: A confirm run decides each needs fix`
- FROM: `### Requirement: The review of a plan names the statements that the confirm run decided`
- TO: `### Requirement: A review names the statements that the confirm run decided`
- FROM: `### Requirement: Each run with read tools of a plan review has a budget`
- TO: `### Requirement: Each run with read tools of a review has a budget`
