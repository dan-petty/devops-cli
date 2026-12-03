## ADDED Requirements

### Requirement: The review reads the trusted replies of the item
The review of a refine proposal SHALL include the text of each trusted reply that refine read in the body of the verification input, beside the issue body and the proposal.

#### Scenario: An item with one trusted reply
- **WHEN** refine reviews a proposal for an item that holds one trusted reply
- **THEN** the body of the verification input holds the text of that reply

#### Scenario: An item with no trusted reply
- **WHEN** refine reviews a proposal for an item that holds no trusted reply
- **THEN** the body of the verification input holds the issue body outside the refine section and no reply section

### Requirement: The review reads the files that the proposal names
The review of a refine proposal SHALL include the start of each repository file that the `block_paths` of the proposal and the `sources` of its `key_questions` name in the `files` of the verification input.

#### Scenario: A block path names a source file
- **WHEN** the proposal of refine holds `src/devops_cli/roadmap/refine/refine_judge.py` in its `block_paths`
- **THEN** the `files` of the verification input holds the text of that file

#### Scenario: A key question source names a source file
- **WHEN** the `sources` of a `key_questions` entry hold `src/devops_cli/roadmap/refine/refine_judge.py` or `src/devops_cli/roadmap/refine/refine_judge.py:1`
- **THEN** the `files` of the verification input holds the text of `src/devops_cli/roadmap/refine/refine_judge.py`

### Requirement: The review reads the files of a named pull request
The review of a refine proposal SHALL include the changed files of each pull request that the issue body, a trusted reply or the proposal names in the `pull_requests` of the verification input.

#### Scenario: The issue body names a pull request
- **WHEN** the body of the item names `PR #123` and the GitHub client returns the files of that pull request
- **THEN** the `pull_requests` of the verification input holds an entry for the number 123 with its files

#### Scenario: The review reads no unnamed pull request
- **WHEN** the body, the trusted replies and the proposal name no pull request
- **THEN** the `pull_requests` of the verification input is empty and the review opens no GitHub session

## MODIFIED Requirements

### Requirement: A refusal of the review is a job failure that a later round fixes
A blocker or major finding of type `false_premise`, `ignores_existing_code` or `spec_delta_wrong`, or a placeholder, that quotes the input and names a place of the proposal or the issue SHALL be open. With an open finding, refine SHALL keep the item New, record `refine.judge` `refused`, the failed check `judge_refused` and the open findings in `refine.judge_findings`, and write no comment. The next request SHALL give them as `judge_findings`. Another finding SHALL be advice.

#### Scenario: The review refuses
- **WHEN** the review finds a major `false_premise` that quotes the problem statement, and a `contrived_test` with no quote
- **THEN** the item stays New, its job record holds `refine.judge` `refused`, `refine.next_step` `retry`, `refine.tries` `1`, `refine.failed_check` `judge_refused` and only the `false_premise` with its evidence in `refine.judge_findings`, and refine writes no comment

#### Scenario: The next round fixes the findings
- **WHEN** a round follows the refusal, and its review finds no open defect
- **THEN** its request holds the `false_premise` in `judge_findings`, the item is Ready with `refine.judge` `approved`, and the job record holds no `refine.tries` and no `refine.judge_findings`

#### Scenario: The third refusal
- **WHEN** the review refuses the same body of a bot item in three rounds
- **THEN** `refine.next_step` is `failed`, the next round makes no proposal call and no review call, and the inbox lists the item in the class `failed`

#### Scenario: A body edit after the third refusal
- **WHEN** a person edits the body after the third refusal
- **THEN** the next round makes one review call, and `refine.tries` starts at `1`

#### Scenario: A quote that the input does not hold
- **WHEN** the review finds a major `false_premise` whose quote is in no text of the input
- **THEN** the item is Ready and its job record holds `refine.judge` `approved`

#### Scenario: A finding about tasks
- **WHEN** the review finds a major `task_order` or `verify_form` finding that quotes the input
- **THEN** the finding is advice, because a proposal holds no task group, and the item is Ready with `refine.judge` `approved`

#### Scenario: A missing-path finding
- **WHEN** the review finds a major `missing_path` finding that quotes the input, and no other open finding
- **THEN** the finding is advice, because a proposal holds no task group, and the item is Ready with `refine.judge` `approved`

#### Scenario: A finding on a key that the proposal does not have
- **WHEN** the review finds a major `false_premise` that quotes the problem statement and names a task group as its place
- **THEN** the finding is advice, because a proposal holds no task group, and the item is Ready with `refine.judge` `approved`

#### Scenario: A finding on a criterion of the proposal
- **WHEN** the review finds a major `false_premise` that quotes the problem statement and names the part `issue` with the text of an acceptance criterion of the proposal
- **THEN** the item stays New and its job record holds `refine.judge` `refused`

#### Scenario: A minor finding
- **WHEN** the review finds a `false_premise` with the severity `minor` or `nit` that quotes the problem statement
- **THEN** the item is Ready with `refine.judge` `approved`
