# roadmap-refine/proposal Specification

## Purpose
The proposal that refine asks of the model: its decisions and questions, its criteria as OpenSpec requirements, the existing-tool answer, the evidence of a stage return, and the form checks with their retries.

## Requirements

### Requirement: A decision names its options and the practice it follows
A decision SHALL list the options it compared, each with the reason it was chosen or rejected, and the refined section SHALL show them. A decision whose answer quotes an owner decision of the body SHALL show "(owner decision)", one with a verified source SHALL show "(best practice)", and one with none SHALL show "(proposed)". An answer SHALL end with only the mark it earns. No decision SHALL make the item wait on a person.

#### Scenario: A sourced decision
- **WHEN** a decision chooses "Use the library" over "Write a parser", cites `src/sample.py`, and gives a reason for each option
- **THEN** the section shows the answer with "(best practice)", the chosen option and the rejected option with their reasons, and the item can be Ready

#### Scenario: A mark copied from an earlier section
- **WHEN** a decision with the verified source `src/sample.py` answers "Use the library. (proposed)"
- **THEN** its answer is "Use the library. (best practice)"

### Requirement: Only a person's decision waits on a person
A pre-build question of kind `person` SHALL be an open question with "(a person decides)", and the item SHALL wait on a person. Post-merge merge questions and post-release live-proof questions SHALL become no open question, and an open question with no "(a person decides)" mark SHALL NOT wait on a person.

#### Scenario: A decision that AGENTS.md reserves for a person
- **WHEN** the proposal asks "Which value does the owner type for the deploy key?" as a `person` question and the proposal passes its form check
- **THEN** the item waits on a person, the Open questions of its refine section hold "Which value does the owner type for the deploy key? (a person decides)", and the comment names Open questions

### Requirement: The body's answered key questions are not asked again
Refine SHALL read the body's "Key questions" section as CommonMark, up to the next heading of the same or a higher level or the start or the end marker of a job block. Only a top-level list item whose first paragraph holds a question mark SHALL be a question. Text after its last question mark, or a block inside the item after that paragraph, SHALL answer it. Refine SHALL send the other questions numbered, and a number that no answer names SHALL be an open question.

#### Scenario: A body that answers its own questions
- **WHEN** the body's "Key questions" hold "- *Which ADR number?* (proposed) The next free one.", "- *Which files?*" with an indented answer under it, and "- #1336 owns the directory."
- **THEN** refine sends no body question and reports no open question

#### Scenario: A body question that no answer names
- **WHEN** the body's "Key questions" hold "- *Which store holds the record?*" and no answer names number 1
- **THEN** "*Which store holds the record?*" is an open question

#### Scenario: A question that wraps, and a paragraph after the list
- **WHEN** the body's "Key questions" hold "- How should refine handle a body" with "that wraps across lines?" on the next line, then a blank line and the paragraph "Context: the Service writes it hourly."
- **THEN** "How should refine handle a body that wraps across lines?" is the one body question

#### Scenario: An alternatives block after the key questions
- **WHEN** the body's "Key questions" hold "- *Which store holds the record?*", and the next line, with no heading between, is the start marker of an alternatives block whose Lacks list holds "- Which parser reads the marker?"
- **THEN** "*Which store holds the record?*" is the one body question

### Requirement: Refine writes each acceptance criterion as an OpenSpec requirement
The refine reply SHALL give each acceptance criterion as `name`, `requirement`, `scenario`, `when` and `then`, and the proposed design SHALL render it as an OpenSpec requirement block: `### Requirement: <name>`, the requirement text, `#### Scenario: <scenario>`, and the `- **WHEN**` and `- **THEN**` lines.

#### Scenario: A criterion in the proposed design
- **WHEN** refine renders a proposal whose criterion has the name `Token cost`, the requirement `The tuner SHALL read the token cost from the ledger.`, the scenario `The ledger has the backend`, the WHEN `the ledger holds records for the backend` and the THEN `the tuner sends no probe`
- **THEN** the section holds `### Requirement: Token cost`, the requirement line, `#### Scenario: The ledger has the backend`, `- **WHEN** the ledger holds records for the backend` and `- **THEN** the tuner sends no probe`, and no `Criterion` or `Verification:` line

#### Scenario: A criterion with the old keys
- **WHEN** a reply gives a criterion as `description` and `verification`
- **THEN** the reply fails validation

### Requirement: A criterion's requirement says SHALL or MUST
The refine reply SHALL be refused when the `requirement` of a criterion does not contain the word SHALL or MUST, as OpenSpec requires of a requirement's text.

#### Scenario: A requirement without the keyword
- **WHEN** a reply's criterion has the requirement `The tuner reads the ledger.`
- **THEN** the reply fails validation with an error that names SHALL and MUST

### Requirement: Refine answers the existing-tool question
The refine reply SHALL carry `existing_tool`: the open, maintained tool or library that covers the need and what it lacks, or the written cost of building instead. Refine SHALL set an item Ready only when that answer is not empty, and SHALL render it under `### Existing Tool Considered`.

#### Scenario: The answer in the proposed design
- **WHEN** refine renders a proposal whose `existing_tool` is `Renovate covers the pin.`
- **THEN** the section holds a `### Existing Tool Considered` heading followed by that text

#### Scenario: An empty answer
- **WHEN** a proposal meets every other readiness rule and its `existing_tool` is empty
- **THEN** refine does not set the item Ready

#### Scenario: A reply without the key
- **WHEN** a reply has no `existing_tool` key
- **THEN** the reply fails validation

### Requirement: The refine reply holds no placeholder text
`RefinementProposal` SHALL use `ReplyText` for `problem_statement`, `existing_tool` and each free-text field of its acceptance criteria, key questions, options and deferred parts, and for each line of `split_offs`. `suspected_block` SHALL stay a plain text, because `none` is a valid value of it.

#### Scenario: x in both required keys
- **WHEN** a reply sets `problem_statement` and `existing_tool` to `x` and gives no acceptance criterion
- **THEN** the schema refuses the reply with two violations of the type `placeholder_text`

#### Scenario: A refusal of the task
- **WHEN** a reply sets `existing_tool` to "Not yet: I need to inspect the repository first."
- **THEN** the schema refuses the reply

#### Scenario: A real answer
- **WHEN** a reply sets `problem_statement` to a sentence and `existing_tool` to "Pydantic covers the schema check."
- **THEN** the schema accepts the reply

#### Scenario: No block
- **WHEN** a reply sets `suspected_block` to `none`
- **THEN** the schema accepts the reply

### Requirement: A placeholder reply is retried once and then fails
Refine SHALL ask the model for the proposal with one retry. A reply that holds a placeholder SHALL go back to the model with the schema report once. A second reply with a placeholder SHALL be a placeholder failure of the item: refine SHALL write the warning of a failed call, SHALL write no mark, no comment and no body for the item, SHALL ask no person and SHALL set no Status. The failure SHALL stay in `failed_items` of the plan.

#### Scenario: The retry answers well
- **WHEN** the first reply holds `x` as the problem statement and the second reply is valid
- **THEN** refine uses the second reply, and the model got two calls

#### Scenario: Two placeholder replies
- **WHEN** both replies hold `x` as the problem statement
- **THEN** the item gets no comment, no body change, no mark and no Status change, and `failed_items` names it

#### Scenario: A placeholder with another violation
- **WHEN** the last reply holds `x` as the problem statement and breaks another rule of the schema
- **THEN** the failure is a normal schema failure of the item

### Requirement: A placeholder failure does not fail the round
`raise_for_failed_items` SHALL NOT count a placeholder failure. A round whose only failures are placeholder failures SHALL succeed, so `FailureLedger` counts no failed round and does not suspend the refine row.

#### Scenario: Only a placeholder failure
- **WHEN** one item of a round fails with a placeholder failure and the others are refined
- **THEN** the round raises no error, and a ledger that ran it three times in a row does not suspend the row

#### Scenario: A placeholder failure and another failure
- **WHEN** one item fails with a placeholder failure and another fails with a timeout
- **THEN** the round raises an error that names the timeout item only

### Requirement: The model reads the evidence of a stage return
The request of a proposal call SHALL hold the key `stage_return`: the text of the newest comment of the stage job after refine's last comment on an item with no `stage.branch`, without the marker and cut to `CONST_ROADMAP_REFINE_MAX_REPLY_TOKENS`, or `null` when there is none. The comments of the stage job SHALL stay out of `replies`.

#### Scenario: The request after a return
- **WHEN** the stage job returned an item with the evidence "It returns a fixed text." and refine looks at the item again
- **THEN** `stage_return` holds "It returns a fixed text.", holds no marker, and `replies` is empty

#### Scenario: The request of an item with no return
- **WHEN** refine refines an item that the stage job never returned
- **THEN** `stage_return` is `null`

### Requirement: The model reads the reason of a rejected plan
The comment of a rejected plan SHALL be a comment of the stage job. It SHALL stay out of `replies`, and `stage_return` SHALL hold its reason, without the marker of the stage job and without the marker of a rejected plan. Refine SHALL give the item one new look after the comment, as it does after any other return of the stage job.

#### Scenario: The request after a rejected plan
- **WHEN** the stage job commented the reason of a rejected plan and returned the item to New, and refine looks at the item
- **THEN** `stage_return` holds the reason, holds no marker, and `replies` is empty

### Requirement: The prompts of refine name the reason of a rejected plan
The prompts of the proposal and of the investigation SHALL say that the reason in `stage_return` can be the reason of a person who rejected a plan, and that the item must not become Ready again with the same proposal.

#### Scenario: The prompts name the case
- **WHEN** a test reads the two prompts
- **THEN** each one names `stage_return` and a rejected plan

### Requirement: A form check failure is a job failure that retries
When the proposal or a `cannot_build` reply fails a form check, refine SHALL write no body, no comment and no Status. It SHALL record the failed check names in `refine.failed_check`, the count of tries in `refine.tries`, and the failure in `refine.failure`. Below `CONST_ROADMAP_REFINE_MAX_TRIES` it SHALL record the next step `retry`, and a later round SHALL refine the item again. The form checks are `problem_statement`, `existing_tool`, `acceptance_criteria`, and `unknown_path`.

#### Scenario: A proposal with no problem statement
- **WHEN** the model returns a proposal whose problem statement is empty, and the item has no earlier try
- **THEN** the item has no person wait, `refine.next_step` is `retry`, `refine.tries` is `1`, `refine.failed_check` is `problem_statement`, and refine wrote no comment

#### Scenario: An empty part of a criterion
- **WHEN** the model returns a proposal whose first acceptance criterion has an empty `then`
- **THEN** the failure text in the record names `acceptance_criteria[0].then`, and refine wrote no comment

#### Scenario: The next round tries again
- **WHEN** a round follows a failed try and nothing changed in the item
- **THEN** the round selects the item and sends one model request for it

#### Scenario: A proposal cites a missing repository path without target mark
- **WHEN** the proposal cites a repository-looking path such as `src/devops_cli/nonexistent_module.py` that is not in the commit tree and not followed by `*(target)*` or `*(example)*`
- **THEN** refine records `refine.failed_check` `unknown_path`, sets `refine.next_step` `retry`, writes no comment and no Status, and makes no review call

#### Scenario: A proposal marks a new file as target
- **WHEN** the proposal cites `src/devops_cli/new_module.py *(target)*`
- **THEN** refine does not fail `unknown_path` for that path

#### Scenario: A cannot-build reply cites a missing repository path
- **WHEN** refine returns a `cannot_build` reply whose `reason` or `missing` cites a repository path absent from the commit tree without `*(target)*`
- **THEN** refine records `refine.failed_check` `unknown_path`, sets `refine.next_step` `retry`, does not apply `CANNOT_BUILD`, and makes no review call

### Requirement: A passing proposal clears the job failure
A proposal that passes the form checks with no job failure SHALL clear `refine.tries`, `refine.failed_check`, `refine.failure`, `refine.failure_class` and `refine.judge_findings` from the job record.

#### Scenario: A later proposal passes
- **WHEN** the model returns a whole proposal after a failed try
- **THEN** the item is refined as before, and its record holds no `refine.tries`, `refine.failed_check`, `refine.failure`, `refine.failure_class` or `refine.judge_findings`

### Requirement: A job failure at the try limit waits on a body edit
When the count of tries reaches `CONST_ROADMAP_REFINE_MAX_TRIES`, refine SHALL record the next step `failed`, and a round SHALL send no model request for the item until a person edits its body or rules older than `CONST_ROADMAP_REFINE_RULES_SINCE` set that step. A failed record with no version SHALL count as older, and its new round SHALL count its tries from 1. A round that records a job failure SHALL record the constant as `refine.rules`.

#### Scenario: The limit is reached
- **WHEN** a proposal fails the same form check on the third round and the limit is 3
- **THEN** `refine.next_step` is `failed`, `refine.tries` is `3`, and the next round sends no model request for the item

#### Scenario: A body edit
- **WHEN** a person edits the body of an item whose next step is `failed`
- **THEN** the next round selects the item, and its count of tries starts at 1

#### Scenario: A failed record of the older rules
- **WHEN** an item holds `refine.next_step` `failed`, `refine.tries` `3`, no `refine.rules` and an unchanged body
- **THEN** the next round refines the item, and its first new failure records `refine.tries` `1`

#### Scenario: A failed record of the present rules
- **WHEN** an item holds `refine.next_step` `failed` and `refine.rules` equal to `CONST_ROADMAP_REFINE_RULES_SINCE`
- **THEN** the next round sends no model request for the item, and the item waits for a body edit

#### Scenario: Three new failures after the new round
- **WHEN** the new round of an item whose `failed` step the older rules set fails 3 times
- **THEN** the third failure records `refine.next_step` `failed` with `refine.rules` at the constant, and the round after it sends no model request for the item

#### Scenario: A failed form check
- **WHEN** a round records the job failure of the form check `acceptance_criteria`
- **THEN** the job record holds `refine.rules` equal to `CONST_ROADMAP_REFINE_RULES_SINCE`

### Requirement: Refine includes code-scanning alert details in proposal context and evidence
When an item names a code-scanning alert, refine SHALL read the alert metadata with one GET request, include the alert rule description in the proposal prompt context, allow the alert URL as a verified source, and record the rule requirement in the key questions design evidence.

#### Scenario: Item names a code-scanning alert
- **WHEN** Refine processes an item that names a code-scanning alert
- **THEN** The request context contains the alert rule description and the refined section holds the alert rule description under key questions

### Requirement: A form check failure names the criterion and the part
The failure that a form check records SHALL name each failed check and, for each failed acceptance criterion, the index of the criterion and the part that failed, such as `acceptance_criteria[0].then`.

#### Scenario: An empty then of the first criterion
- **WHEN** a round reads a proposal whose first acceptance criterion has an empty `then`
- **THEN** `refine.failure` holds `acceptance_criteria[0].then`

### Requirement: The next request carries the whole earlier failure
When the job record of the item holds `refine.failure`, the next proposal request SHALL carry that whole text in `judge_findings` beside the open findings of the review, and SHALL NOT cut it with a character cap.

#### Scenario: An empty then of the earlier try
- **WHEN** a round follows a try whose first criterion had an empty `then`
- **THEN** the request of the round holds the failure text, which names `acceptance_criteria[0].then`

#### Scenario: A long earlier failure
- **WHEN** a test calls `_judge_findings` with a job record whose form-check failure is longer than 2000 characters
- **THEN** the findings that the next request carries hold the whole text

### Requirement: A post-merge question converts to a pending-person criterion
`validate_proposal` MUST convert a `person` question asking who or when merges the pull request, record, ADR, change, or draft — or who runs or confirms a live proof after delivery — into an acceptance criterion named `Pending a person after the merge` with no open question.

#### Scenario: Merge and post-release live-proof questions leave no open question
- **WHEN** scripted proposals ask "Who merges the pull request?", "When does the pull request merge?", or "Who confirms the live proof after the merge and the release?" as `person` questions
- **THEN** `validate_proposal` returns no open question, adds one criterion named `Pending a person after the merge`, `check_ready` returns true, and `next_step_of` returns `ready`

### Requirement: Pre-build person questions still wait
`validate_proposal` MUST keep a `person` question open when its answer changes the pre-build plan, including a secret value, hardware or an edit of the devops-cli user configuration file `config.yaml`, also when the question mentions merging.

#### Scenario: Pre-build person questions hold the item
- **WHEN** a proposal asks "Which value does the owner type for the deploy key?", "Which config.yaml setting enables the merge?", and "Which disk does the owner put in the node before the deploy?" as `person` questions
- **THEN** all three stay in `open_questions`, `check_ready` returns false, and `next_step_of` returns `person`

### Requirement: Resolve record in the refine request
Refine SHALL add a `resolved` key to its request dict that holds the resolve record and the latest resolve comment.

#### Scenario: Resolve record and comment in the request
- **WHEN** A test builds the refine request of an item whose record block holds a resolve record and whose comments hold a newer comment with the resolve marker
- **THEN** The request dict holds a `resolved` key whose value holds that record and that marked comment

### Requirement: Answered question is not asked
Refine SHALL treat each question hash in `resolve.answers` as answered and SHALL NOT ask that question again.

#### Scenario: Answered hash is not asked
- **WHEN** A test gives refine a key question whose hash `resolve.answers` holds
- **THEN** The proposal holds no question for that hash

### Requirement: P_STEP answer becomes a criterion
Refine SHALL turn a `P_STEP` resolve answer into the acceptance criterion named 'Pending a person after the merge' and SHALL NOT hold the item from Ready.

#### Scenario: P_STEP criterion does not hold the item
- **WHEN** A test gives refine a `P_STEP` resolve answer for each open question of an item
- **THEN** The proposal holds the criterion 'Pending a person after the merge' and the round sets the item Ready

### Requirement: OWNER frame closes its question
Refine SHALL link an `OWNER` frame to the key question of its hash and SHALL NOT ask that question again.

#### Scenario: OWNER frame closes the question
- **WHEN** A test gives a resolve record with an `OWNER` frame for a key question
- **THEN** The request carries the frame's answer in the owner answer input and the proposal holds no person question for that question

### Requirement: Owner decision needs a verified quote
Refine SHALL write the '(owner decision)' mark and the 'Owner decisions' heading only for an answer whose exact quote matches a tracked document or a comment of a trusted author.

#### Scenario: Answer with no verified quote
- **WHEN** A test gives a resolve answer that carries no exact quote
- **THEN** The proposal marks the answer '(proposed, by the rule of #N)' and writes neither the mark nor the heading

### Requirement: Verified quote writes an owner decision
Refine SHALL mark an answer '(owner decision)' and cite the source of its exact quote when the quote matches a tracked document.

#### Scenario: Verified quote
- **WHEN** A test gives a resolve answer with an exact quote from a tracked document
- **THEN** The proposal marks the answer '(owner decision)' and its sources name the path of the quoted document

### Requirement: Ready from resolve answers alone
Refine SHALL reach Ready from resolve answers alone when each key question has an answer.

#### Scenario: Resolve answer for every key question
- **WHEN** A test in `tests/roadmap/refine/` gives refine an item with a resolve answer for each key question and no person reply
- **THEN** The proposal holds no person question and the round sets the item Ready

### Requirement: A split requires at least two parts
`RefinementProposal` SHALL refuse `fits_one_pr` `false` when `split_offs` holds fewer than 2 parts, and the `Fit` section MUST render the true count of `split_offs` without any fallback.

#### Scenario: Reply with an empty or single-part split
- **WHEN** a refine reply has `fits_one_pr` `false` and fewer than 2 items in `split_offs`
- **THEN** schema validation refuses it so `chat_structured` retries and no record holds `refine.next_step` `split` with fewer than 2 parts

### Requirement: The refine reply holds no cut text
`ReplyText` SHALL refuse a text that ends in a cut marker, with the error type `placeholder_text`. A cut marker is `(truncated)`, or `[truncated` followed by any text up to `]`, with an optional `...` or `…` before it, in any case. A text that names the marker before its end SHALL stay valid.

#### Scenario: A deferred part that ends in a cut marker
- **WHEN** a reply gives a deferred part whose `problem` is ``It reports no group for band `review`... (truncated)``
- **THEN** the schema refuses the reply with the type `placeholder_text`, the reply goes back to the model once, and a second such reply files no issue and writes nothing to the item

#### Scenario: The marker in a sentence
- **WHEN** a reply sets `problem_statement` to `The summary ends in "(truncated)" today, and this change keeps it whole.`
- **THEN** the schema accepts the reply

### Requirement: A criterion names only commands that run

The form check `unrunnable_command` SHALL fail a proposal whose criterion `when` or `then` names a `devops` command that the command tree does not take, in a code span or as `uv run devops ...` in plain text, or a `pre-commit run` command that names a hook that the `.pre-commit-config.yaml` of the commit does not hold, or a hook that does not run in the stage of the command. The failure SHALL name the part and the command, and the next request SHALL give it to the model.

#### Scenario: A deleted devops command

- **WHEN** `form_check_details` reads a criterion whose `when` is `uv run devops ci --check --only docs` *(example)* runs
- **THEN** it names `acceptance_criteria[0].when` and the command `devops ci` *(example)*, and `form_checks` holds `unrunnable_command`

#### Scenario: A hook of the stage manual

- **WHEN** `form_checks` reads a criterion that names `uv run pre-commit run kube-linter --all-files`, with the hook `kube-linter` in the stage `manual` only
- **THEN** it holds `unrunnable_command`, and the same command with `--hook-stage manual` passes

### Requirement: A command that a criterion adds or rejects needs no resolution

A `devops` command that the problem statement, or the name or the requirement of any criterion, names, one after a negation word and one that the mark `(target)` or `(example)` follows SHALL pass the form check `unrunnable_command`. A hook that the `.pre-commit-config.yaml` does not hold SHALL pass it in the same cases, only for its id as a whole word inside a code span. A hook of the config in a stage that it does not run in SHALL still fail.

#### Scenario: A command that the criterion adds or rejects

- **WHEN** `form_checks` reads a criterion whose requirement names `devops ci` *(example)*
- **THEN** it holds no `unrunnable_command`

#### Scenario: A hook that the requirement names

- **WHEN** `form_checks` reads a criterion that runs `pre-commit run sloth-render`, whose requirement names the hook in a code span, `sloth-render`, with no such hook in the config
- **THEN** it holds no `unrunnable_command`, and the same command holds it when the requirement names the hook in plain words only, or names only a longer id

#### Scenario: A hook id in plain words

- **WHEN** `form_checks` reads a criterion that runs `pre-commit run sloth-render`, whose requirement holds `sloth-render` as a plain word, as a part of a longer id, or between two code spans
- **THEN** it holds `unrunnable_command`

#### Scenario: A hook id in plain words near a negation or a target mark

- **WHEN** `form_checks` reads a criterion that runs `pre-commit run check`, with no such hook in the config, and the word `check` in plain words stands after a negation word or before the mark `(target)`
- **THEN** it holds `unrunnable_command`, and it holds none when the code span `pre-commit run check` stands after the negation word or before the mark

#### Scenario: A stage mismatch of a hook of the config

- **WHEN** `form_checks` reads a criterion that runs `pre-commit run kube-linter` in the stage `pre-commit`, whose requirement names `kube-linter`, with the hook in the stage `manual` only
- **THEN** it holds `unrunnable_command`

### Requirement: The unknown_path failure says how to clear it
The failure text of the check `unknown_path` SHALL name each missing path and say to write `*(target)*` right after a path that the change creates, and to correct a path that exists elsewhere. The task files of the proposal step SHALL say that a `when` or a `then` that names a file that the change creates marks it `*(target)*`, and that a command that serves only as test input, or that must fail, is marked `*(example)*`.

#### Scenario: A round that cites a file that the change creates
- **WHEN** a proposal cites `.github/workflows/labels.yml` in a `when`, the commit tree has no such path, and no mark follows it
- **THEN** refine records `refine.failed_check` `unknown_path`, and `refine.failure` names the path, `*(target)*` and the correction of a path that exists elsewhere

#### Scenario: A criterion with a marked path
- **WHEN** `form_check_details` reads a criterion that names `src/new_file.py` *(target)* in its `when`
- **THEN** it returns no detail

### Requirement: The source check of a refine item reads each cited file once

The source check of one refine item SHALL read each cited file at the item's sha in at most one `git cat-file --batch` process, and SHALL keep the content of a file for the other sources that cite it. A cited path that the sha does not hold, or that is not a blob, SHALL map to no content, so the source check rejects it.

#### Scenario: Three cited sources in two files at one sha

- **WHEN** the source check of one refine item validates three cited sources in two different files at one sha
- **THEN** the item starts at most two git processes, and at most one for each of the two different files

#### Scenario: A cited path that the sha does not hold

- **WHEN** the source check of one refine item validates a cited path that the sha does not hold and a cited file that the sha holds
- **THEN** the source check rejects the missing path and accepts the cited file that the sha holds

#### Scenario: A cited path that is a directory

- **WHEN** the source check of one refine item validates the cited path `src`, and `src` is a tree at the item's sha
- **THEN** the source check rejects the cited path

#### Scenario: A CRLF file or a binary blob before a valid file in one batch

- **WHEN** the batch read of one refine item holds a cited file with CRLF line endings, a cited blob that is not UTF-8 and a valid cited file, in that order
- **THEN** the batch read gives the valid cited file its own content, and the source check accepts a source that the valid cited file holds

### Requirement: The refine request lists the hooks of the commit

The request of the proposal step and the request of the investigation SHALL hold `precommit_hooks`, the hooks that the form check `unrunnable_command` reads from the `.pre-commit-config.yaml` of the commit. Each entry SHALL hold the `id` of the hook and its `stages`, which is an empty list when the config gives the hook no stage. The list SHALL be empty when the commit holds no config, or a config that does not parse.

#### Scenario: A commit with hooks

- **WHEN** a round refines an item at a commit whose config holds `kube-linter` in the stage `manual` and a remote hook `check-yaml` with no stage
- **THEN** each of the two requests holds `{"id": "kube-linter", "stages": ["manual"]}` and `{"id": "check-yaml", "stages": []}`

#### Scenario: A commit with no config

- **WHEN** a round refines an item at a commit with no `.pre-commit-config.yaml`
- **THEN** `precommit_hooks` is an empty list in each of the two requests

### Requirement: The refine instructions name no hook of one repository

The instructions of the proposal step and of the investigation SHALL point to `precommit_hooks` for a proof command, and SHALL name no hook in a `pre-commit run` command.

#### Scenario: A repository with no hook

- **WHEN** `unrunnable_commands` reads the instructions of each step with a table that holds only the placeholder `<id>`
- **THEN** it returns no line, and the instructions of each step hold `precommit_hooks`

### Requirement: The refine input holds the failed job lines of an incident
The refine proposal request of an incident SHALL hold the `body` of the issue, with each failed job name, failed step and error line of the incident.

#### Scenario: Refine input built from an incident body
- **WHEN** a test builds the refine proposal request from the body of the incident that the test filed on the GitHub API fake
- **THEN** the request body holds the failed job name, its failed step and the error lines

### Requirement: Refine checks a design reply before it writes the section
The refine job SHALL run `find_secret`, which compares `redact_text` with its input, on the rendered `Proposed design` section of a design reply before it writes that section to an issue. When `redact_text` changes the rendered text, the refine job SHALL reject the reply and SHALL NOT write the changed text to the issue.

#### Scenario: A design reply with a masked example is rejected before write
- **WHEN** A refine test supplies a design reply whose rendered section differs after `redact_text`.
- **THEN** The refine write path rejects that reply and writes no section that holds the changed text.

### Requirement: Refine asks for one replacement design reply
When `redact_text` changes the rendered section of a design reply, the refine job MUST ask the proposal model one more time, in the same `draft_round` call, for a design whose rendered section `redact_text` leaves unchanged. The replacement request MUST hold the first changed line number and mask label from `find_secret` and MUST NOT hold the changed text. A design reply passes only after at most one replacement request.

#### Scenario: A masked first reply is replaced by a readable reply
- **WHEN** The first design reply differs after `redact_text` and the second design reply is unchanged by `redact_text`.
- **THEN** The refine job writes the second design and does not write the first design.

### Requirement: Refine returns an item after repeated masked design replies
When every design reply in the bounded retry differs after `redact_text`, the refine job MUST write no design section, MUST set the item's next step to `edit`, MUST NOT mark the item Ready, and MUST post a comment that holds the first changed line number and the mask label from `find_secret`.

#### Scenario: A repeated masked reply returns the item with a line comment
- **WHEN** Every design reply in the bounded retry differs after `redact_text`.
- **THEN** The refine job writes no design section, posts a comment with the first changed line number and mask label from `find_secret`, sets the next step `edit`, and does not mark the item Ready.

### Requirement: An item with repeated masked replies waits for an answer
After a round in which every design reply differs after `redact_text`, refine MUST make no model call for the item until its body or the answers of resolve change. For an item that a person set to Ready, a trusted comment SHALL also end the wait.

#### Scenario: A person set the item to Ready
- **WHEN** every design reply for an item that a person set to Ready differs after `redact_text`, and nobody edits the body
- **THEN** the item stays Ready with the next step `edit`, and the next round makes no model call for it

#### Scenario: A person answers in a comment
- **WHEN** a Ready item waits with the next step `edit`, and a trusted person then comments on it
- **THEN** the next round refines the item one time

### Requirement: The whole text of a refine failure stays
The refine code MUST NOT cut the text of a failure or of the review findings with a fixed character cap.

#### Scenario: A long open question
- **WHEN** a round leaves open a question of more than 500 characters, and its searches found no source
- **THEN** `refine.failure` holds the whole question and ends with the searches

### Requirement: The hook stage refusal names the stage of the command and the stages of the hook

The failure text of the form check `unrunnable_command` for a `pre-commit run` command whose hook
of the `.pre-commit-config.yaml` does not run in its stage SHALL name the stage of the command and
the stages of the hook. A command with no `--hook-stage` SHALL name `pre-commit`. The text SHALL
name the way out for a change that adds the stage. The check SHALL still fail such a command.

#### Scenario: A command in the stage pre-push of a hook of the stage manual

- **WHEN** `unrunnable_commands` reads a criterion that names `` `pre-commit run openspec-archived --hook-stage pre-push` ``, with the hook `openspec-archived` in the stage `manual` only
- **THEN** the failure text holds `the hook does not run in the stage pre-push`, holds `--hook-stage manual`, and holds that a change that adds the stage uses another command that proves the criterion, for example the command that CI runs

#### Scenario: A command with no hook stage

- **WHEN** `unrunnable_commands` reads a criterion that names `` `pre-commit run openspec-archived` ``, with the hook `openspec-archived` in the stage `manual` only
- **THEN** the failure text holds `the hook does not run in the stage pre-commit`
