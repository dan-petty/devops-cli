# roadmap-refine/review Specification

## Purpose
The review of a Ready refine proposal for an item of a bot: the agent run with read tools and a budget of its own, the refusals that a later round fixes, and the approval of an unchanged body.

## Requirements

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

### Requirement: The review keeps the approval of an unchanged body
Refine SHALL make no review call for an item that holds `refine.judge` `approved` with an unchanged body. A body edit SHALL end the approval, and the next round SHALL review the new proposal.

#### Scenario: An approved item that a round looks at again
- **WHEN** a round looks again at an item that holds `refine.judge` `approved`, and its body is unchanged
- **THEN** refine keeps the approval and makes no review call

#### Scenario: A body edit after a refusal
- **WHEN** a person edits the body after a refusal, and the review finds no open defect
- **THEN** the next round makes one review call and sets the item Ready

### Requirement: The refine review verifies against the code-scanning alert rule description
When an item names a code-scanning alert, the refine review SHALL supply the rule description of the alert in the verification input body, and the review SHALL refuse a proposal that contradicts the alert rule description.

#### Scenario: An item naming an alert has the alert rule description in the review input
- **WHEN** An item names a code-scanning alert number
- **THEN** The verification input body holds the alert rule description

#### Scenario: Proposal contradicts the alert rule
- **WHEN** An item names a code-scanning alert and the proposal addresses a different scanner rule
- **THEN** The review refuses the proposal with a false premise defect and keeps the item in status New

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

### Requirement: Judge refusals extend tries up to ceiling 5 while findings fall
From `CONST_ROADMAP_REFINE_MAX_TRIES` below `CONST_ROADMAP_REFINE_MAX_TRIES_CEILING` (5) on the same body, `judge_refused` SHALL set `refine.next_step` to `retry` when the prior failed round was `judge_refused` and open findings fall, and `refine.failure` SHALL name the extension and both counts.

#### Scenario: Falling judge findings extend tries limit and report both counts
- **WHEN** An item holds `refine.tries` `2` and `judge_refused` with 2 open findings on the same body, and the judge refuses again with 1 open finding.
- **THEN** `refine.next_step` is `retry`, `refine.tries` is `3`, and `refine.failure` names the extension along with counts `2` and `1`.

### Requirement: Flat counts, other checks, and ceiling 5 fail the job
Non-`judge_refused` checks, flat or rising finding counts at try 3 or 4, and `tries >= 5` SHALL set `refine.next_step` to `failed`.

#### Scenario: Flat findings or ceiling 5 ends retries
- **WHEN** Open findings stay flat at try 3, a form check fails at try 3, or tries reach 5 even with falling findings.
- **THEN** `refine.next_step` is `failed`.

### Requirement: Refine reviews every Ready proposal
When the proposal for any New item (bot or person) is ready, refine SHALL send the issue, proposal, and ADR index to `refine_judge` with the model of task `ai.tasks.refine_review` before planning deferred parts. With no open finding, refine SHALL set the item Ready and record `refine.judge` `approved`.

#### Scenario: A Ready item of a person is reviewed
- **WHEN** the proposal for a New item authored by a person is ready and the review finds no open defect
- **THEN** the item is Ready and its job record holds `refine.judge` `approved`

### Requirement: Refine reviews every cannot-build verdict
When a refine reply returns `cannot_build` and passes `unknown_path`, refine SHALL send it to `refine_judge` with `cannot_build` set. If `refine_judge` refuses the verdict, refine SHALL record `refine.judge` `refused`, `refine.failed_check` `judge_refused`, and `refine.judge_findings`, write no comment, and NOT apply `CANNOT_BUILD`.

#### Scenario: A refused cannot-build verdict does not stop the item
- **WHEN** a refine reply returns `cannot_build` with valid paths and `refine_judge` refuses it with an open finding
- **THEN** the item stays New, does not receive `CANNOT_BUILD`, writes no comment, and records `refine.judge` `refused` and `refine.judge_findings`

### Requirement: The review of refine reads repository facts with tools
When `refine_judge` runs with a `Model` client and a repository source, it SHALL pass read-only `search_code`, `list_files` and `read_file` tools, attach the repository's ADR index (`docs/adr/`), and append files read via tool calls to `VerificationInput.files` so open-finding evidence checks accept quotes from those reads.

#### Scenario: Judge run receives search_code and read_file tools and ADR index
- **WHEN** `refine_judge.judge` runs with a `Model` client on a repository with `docs/adr/` entries
- **THEN** the agent exposes `search_code`, `list_files` and `read_file` tools and receives the ADR index alongside the proposal and issue body

### Requirement: The review runs with a budget of its own
The review SHALL run through `investigate()` with the limits `CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS` and `CONST_ROADMAP_REFINE_JUDGE_MAX_TOOL_CALLS`, count each tool call for the toolset `judge` of the row `refine`, and keep the spend type `judge` and the stage `refine`. A review that stops with no reply SHALL log a `refine_judge` error result line and SHALL raise a typed `AIClientError` with step `judge`, so it approves no item.

#### Scenario: Tool calls without end
- **WHEN** the model answers each request of the review with a tool call
- **THEN** the review stops within `CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS` requests, logs a `refine_judge` line with `result=error` and `class=limit_reached`, and raises `AgentLimitReachedError` (a subclass of `AIClientError`) with step `judge`

#### Scenario: Output retries run out
- **WHEN** the review stops because its reply fails output validation past `output_retries`
- **THEN** the review logs a `refine_judge` line with `result=error` and `class=parser` and raises `StructuredOutputValidationError` with step `judge`

#### Scenario: A review with 2 tool calls
- **WHEN** the review makes 2 tool calls and gives a verdict
- **THEN** the result line `refine_judge` has `tool_calls=2`, and the counter `devops_cli_roadmap_tool_calls_total` counts each call with the toolset `judge`

### Requirement: Refusal result lines name the first open finding rule
When `refine_judge` refuses a proposal or `cannot_build` verdict, its `refine_judge` job result line SHALL include the name field `finding` set to the `DefectType` value of the first open finding. When `refine_judge` approves, its result line SHALL omit `finding`.

#### Scenario: Refusal records the leading rule of the first open finding
- **WHEN** `refine_judge` refuses a proposal with open findings `[false_premise, ignores_existing_code]`
- **THEN** the logged `refine_judge` result line has `result=refused` and `finding=false_premise`

#### Scenario: Approval omits the finding field
- **WHEN** `refine_judge` approves a proposal with zero open findings
- **THEN** the logged `refine_judge` result line has `result=approved` and does not include a `finding` key
