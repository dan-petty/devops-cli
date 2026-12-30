# roadmap-failure-taxonomy Specification

## Purpose
The failure taxonomy of the implement job: the classes of a failure, the pure classifier that maps the evidence of a stop to one class, and the one table that gives each class its default action. The stop comment, the job record and the metrics of the roadmap use the class.

## Requirements

### Requirement: The failure classes

The failure taxonomy SHALL have these 30 classes: `provider`, `parser`, `test`, `lint`, `types`, `plan_defect`, `premise_false`, `oom`, `timeout`, `refused_tool`, `refused_reply`, `conflict`, `ci_infra`, `no_change_in_fix`, `tests_lost`, `head_moved`, `output_cap`, `read_only_path`, `limit_reached`, `outside_plan`, `git_config`, `plan_unreadable`, `form_check`, `spend_limit`, `infra_plan_publish`, `infra_plan`, `network`, `unschedulable`, `job_start_failed` and `verdict_mismatch`.

#### Scenario: The class list

- **WHEN** a test reads the classes of the taxonomy
- **THEN** it finds these 30 and no other

#### Scenario: The class of a form check

- **WHEN** a test reads the default action of `form_check`
- **THEN** it is `retry`

#### Scenario: The class of a publish phase that names no typed error

- **WHEN** a test reads the class of the result line that the publish phase of `infra-plan` wrote when it could not post the comment with no typed error
- **THEN** it is `infra_plan_publish`, and `ACTION_BY_CLASS` gives it `wait`

#### Scenario: The class of a posted failed plan

- **WHEN** a test reads the class of the result line that the publish phase of `infra-plan` wrote for a plan with status `failed`
- **THEN** it is `infra_plan`, and `ACTION_BY_CLASS` gives it `wait`

### Requirement: A pure classifier
`classify_failure` SHALL map the error text, the exit status, the refusal of a tool, the name of the check and the log of the check to one class, and SHALL read no file, make no request and change no state. It SHALL NOT read the last message of the agent. Input that no rule matches SHALL be `ci_infra`.

#### Scenario: A provider error
- **WHEN** the text holds `ModelHTTPError: HTTP 503`
- **THEN** the class is `provider`

#### Scenario: The parser beats the provider
- **WHEN** the text holds the HTTP 400 of Ollama (`Ollama_chatException`)
- **THEN** the class is `parser`

#### Scenario: A signal exit status
- **WHEN** the exit status is 137
- **THEN** the class is `oom`, whatever the text says

#### Scenario: A check name with no sign in the log
- **WHEN** the text is "The check Test Job Duration failed." and the check is `Test Job Duration`
- **THEN** the class is `ci_infra`

#### Scenario: Fail-to-Pass Check name
- **WHEN** the check is `Fail-to-Pass Check` and no earlier rule matches
- **THEN** the class is `test`

#### Scenario: The log of a check
- **WHEN** the text is empty and the log of the check holds `ruff-check....Failed`
- **THEN** the class is `lint`

#### Scenario: A claim of the agent
- **WHEN** a test searches the fields of the evidence for the last message of the agent
- **THEN** it finds none, and a text that says "already implemented" in a stop for another cause gives that cause

#### Scenario: Unknown input
- **WHEN** the evidence is empty, or no rule matches
- **THEN** the class is `ci_infra`

### Requirement: Real excerpts map to their class
The table test of the classifier SHALL use the stop texts of the issues #2175, #2735 and #2747, the failed-test text of #2924, and synthetic stop texts that follow the stop patterns of #3476, and SHALL cover all 17 classes.

#### Scenario: The excerpts
- **WHEN** the table test runs offline
- **THEN** the `mypy` stop of #2175 is `types`, the tool retries of #2735 are `refused_tool`, the Ollama error of #2747 is `parser`, the failed tests of #2924 are `test`, and each synthetic stop has the class of its pattern

### Requirement: One default action for each class

`ACTION_BY_CLASS` SHALL give each class exactly one default action: `provider`, `timeout`, `ci_infra`, `head_moved`, `form_check`, `network`, `unschedulable` and `job_start_failed` `retry`; `test`, `lint`, `types` and `conflict` `repair`; `plan_defect` `amend`; `premise_false` `return`; `oom`, `output_cap` and `limit_reached` `raise_limit`; each other class `wait`.

#### Scenario: The table

- **WHEN** a test reads the table
- **THEN** its keys are the 30 classes and each value is the action above
- **THEN** `verdict_mismatch` has the action `wait`

#### Scenario: A new runner image and a lost test

- **WHEN** an item stopped with the class `tests_lost`, and the digest in the template differs from the digest of its Job
- **THEN** the rule `digest` does not clear the stop

### Requirement: A refused verification command is a refused tool
The classifier SHALL give the class `refused_tool` to the text of a stop that starts with the message in which the step refused a verification command, for a program, an option, a shape or a length. It SHALL read this rule before the rules for the other causes, whatever words the command or the reason holds. The rule SHALL follow the message of the step. The default action of the class SHALL stay `wait`.

#### Scenario: A refused program
- **WHEN** a step refuses the verification command `curl http://example.com`, and the reason lists `mypy` and `ruff` among the allowed programs
- **THEN** the class is `refused_tool` and the action is `wait`

#### Scenario: A refused option and a refused shape
- **WHEN** a step refuses `! git grep -O name src/`, `! git grep -n name src/ | cat` or a command longer than 2000 characters
- **THEN** the class is `refused_tool` and the action is `wait`

#### Scenario: A command that ran and failed
- **WHEN** the stop reason says that `uv run mypy --strict -- a.py` exited with status 1
- **THEN** the class is `types`

#### Scenario: A command with the words of another cause
- **WHEN** a step refuses `python -m pytest tests/roadmap/test_rate_limit.py`, or a search for `timed out`, `out of memory` or `merge conflict`
- **THEN** the class is `refused_tool` and the action is `wait`

### Requirement: A stop on a read-only path is not retried
A stop whose text holds `Read-only file system` or `EROFS` SHALL have the class `read_only_path` and the action `wait`. It SHALL NOT have the class `ci_infra` or the action `retry`, and the rule `digest` SHALL NOT clear it on a new runner image.

#### Scenario: A read-only path error
- **WHEN** a command of the job stops with `OSError: [Errno 30] Read-only file system`
- **THEN** the class of the stop is `read_only_path` and the action left is `wait`

#### Scenario: A new runner image
- **WHEN** an item is Blocked with the class `read_only_path` and the template names a new digest
- **THEN** the item stays Blocked until a trusted `implement: retry`

### Requirement: A spent budget asks for a higher limit
A stop with the class `limit_reached` SHALL have the action `raise_limit`.

#### Scenario: A spent budget
- **WHEN** a run stops because it reached `roadmap.implement.max_requests`
- **THEN** the class of the stop is `limit_reached` and the action left is `raise_limit`

### Requirement: An exception type gives a failure class
The module `failure.py` SHALL hold the tuple `CLASS_BY_EXCEPTION` of (exception type, failure class), most specific first, and `failure_class_of` SHALL return the class of the first entry that the exception matches by `isinstance`. The last entry SHALL be `DevOpsCLIError`. `OutputTokenLimitError`, the error of a structured reply that the output token limit cut, SHALL give `output_cap`, which is not in `INFRA_CLASSES`.

#### Scenario: A mapped exception
- **WHEN** a test gives each mapped exception type to `failure_class_of`
- **THEN** `RoadmapItemChangedError` gives `head_moved`, `StructuredOutputValidationError` gives `parser`, `AIKeySpendLimitError` gives `spend_limit`, `OutputTokenLimitError` gives `output_cap`, `AIClientError` gives `provider`, `RoadmapStageError` gives `plan_defect`, and `GitHubOperationError`, `GitOperationError`, `ToolExecutionError` and `DevOpsCLIError` give `ci_infra`

#### Scenario: A subclass with no entry
- **WHEN** the exception is a subclass of a mapped type that has no entry of its own
- **THEN** the class is the class of its parent

#### Scenario: A reply that the output token limit cut
- **WHEN** `run_structured_output` gets `OutputTokenLimitExceeded` from pydantic-ai, with or without a `ValidationError` as its cause
- **THEN** it raises `OutputTokenLimitError` with the output token limit of the call and the output tokens of the last reply, `failure_class_of` gives `output_cap`, and `output_cap` is not in `INFRA_CLASSES`

### Requirement: A cut reply is asked for again
When the output token limit cuts a reply in a run of `run_structured_output` or `investigate`, streamed or not, the capability `CutReplyRetry` SHALL send the same request again. It SHALL take at most `CONST_AI_OUTPUT_LIMIT_ATTEMPTS` cut replies for each step, which is 2, and SHALL keep the messages and tool results of the run. A reply that holds a complete JSON object, or tool calls that all have complete arguments, SHALL stay.

#### Scenario: The second reply is complete
- **WHEN** the limit cuts the first reply and the second reply is valid
- **THEN** the run returns the second reply after 2 model requests

#### Scenario: A complete reply ends at the limit
- **WHEN** the first reply holds a valid answer and has the finish reason `length`
- **THEN** the run returns that reply after 1 model request

### Requirement: A cut reply has a record and an error class
Each cut reply SHALL write its own spend record. When the limit cuts the last reply, `run_structured_output` and the refine judge SHALL raise `OutputTokenLimitError`.

#### Scenario: The ledger holds each reply
- **WHEN** the limit cuts the first reply and the second reply is valid
- **THEN** the spend ledger holds 2 records, each with the tokens and the seconds of its own request

#### Scenario: The limit cuts each reply
- **WHEN** the limit cuts the first reply and the second reply
- **THEN** `run_structured_output` raises `OutputTokenLimitError` after 2 model requests

#### Scenario: The limit cuts each reply of the refine judge
- **WHEN** the limit cuts the two replies of the refine judge
- **THEN** the judge raises `OutputTokenLimitError` with the step `judge`, and the class of the result line is `output_cap`

### Requirement: A step has a name
The module `failure.py` SHALL hold `StepName`, a string enum of the steps that the jobs name: `plan`, `apply`, `investigate`, `place`, and the steps that only the metric `devops_cli_roadmap_step_seconds` names, such as `select` and `publish`. A failed job SHALL record only a step that it records today. A stored step SHALL stay a string that `StepName` reads. The values SHALL be unique one-word strings.

#### Scenario: The step names
- **WHEN** a test reads the values of `StepName`
- **THEN** it finds `plan`, `apply`, `investigate`, `place`, `select` and `publish`, each once, and each one word
- **AND** only the metric names `select` and `publish`

#### Scenario: An old record
- **WHEN** a record of a failed stage item holds the step `plan` written before the new members existed
- **THEN** the step is a member of `StepName` and the item waits for the time of its failure class

### Requirement: A failure class has a wait
The module `failure.py` SHALL hold the read-only mapping `RETRY_AFTER` from each class that `CLASS_BY_EXCEPTION` gives to a `timedelta`: `provider` 1 hour, `parser` 6 hours, `plan_defect` 1 hour, `ci_infra` 1 hour, `head_moved` 0, `plan_unreadable` 6 hours, `spend_limit` 1 hour and `output_cap` 6 hours. The keys of `RETRY_AFTER` SHALL be exactly the classes of `CLASS_BY_EXCEPTION`, and no value SHALL be `None`.

#### Scenario: The keys
- **WHEN** a test reads the keys of `RETRY_AFTER` and the classes of `CLASS_BY_EXCEPTION`
- **THEN** the two sets are equal

#### Scenario: The waits
- **WHEN** a test reads the value of each key
- **THEN** it finds 1 hour for `provider`, `plan_defect`, `ci_infra` and `spend_limit`, 6 hours for `parser`, `output_cap` and `plan_unreadable`, and 0 for `head_moved`

### Requirement: A rebase that does not start is no conflict
When git refuses to start a rebase of the implement job, as in a checkout that holds changes, the job SHALL run no `git rebase --abort`, its reason SHALL say that the rebase did not start, and the stop SHALL have the class `ci_infra`, not `conflict`. A new Job starts from a new clone, so the default action `retry` applies.

#### Scenario: A checkout that holds a changed file at the start
- **WHEN** a tracked file of the checkout is changed when the job rebases
- **THEN** the item stops at the rebase with the class `ci_infra`, the comment says that the rebase did not start and names no abort, and the job runs no `git rebase --abort`

### Requirement: The foreign-change stop carries outside_plan
The stop of an extra repair turn whose turn changed a path outside the allowed set SHALL carry `FailureClass.OUTSIDE_PLAN`, and its class SHALL NOT depend on the path text or the failed check name.

#### Scenario: A foreign path after an extra turn
- **WHEN** an extra repair turn changes a path outside `ask.may_change` and outside the change `tasks.md`
- **THEN** `_extra_turn` returns `_Failure` with `klass` set to `FailureClass.OUTSIDE_PLAN`

#### Scenario: The path text holds classifier words
- **WHEN** the foreign path list holds a word such as `pre-commit` or `ci`
- **THEN** the stop class remains `FailureClass.OUTSIDE_PLAN` and the action is `wait`

### Requirement: A spent provider key waits for a person
`classify_failure` SHALL give `spend_limit` to a text that holds the text of `AIKeySpendLimitError`, which the rule makes from `ERRORS.ai.provider_key_spend_limit`. That rule SHALL come before each other rule of the text, and after the rules of the pod and the exit status. A stop with the class `spend_limit` SHALL have the action `wait`, and SHALL NOT count toward `roadmap.stage.plan_defect_limit`.

#### Scenario: The log of a stage Job on a spent key
- **WHEN** the text is the log tail of a stage Job that holds an earlier line with `timed out` and ends with `Could not run the stage Job: The provider key reached its spend limit (HTTP 403). A person raises the spend limit of the key at the provider, or changes the key.`
- **THEN** the class is `spend_limit` and the action left is `wait`

#### Scenario: The raw text of the provider
- **WHEN** the text holds `Key limit exceeded` and no text of `AIKeySpendLimitError`
- **THEN** the class is not `spend_limit`

#### Scenario: A refused key
- **WHEN** the text is `Could not run the stage Job: The model refused the key (HTTP 403).`
- **THEN** the class is not `spend_limit`

### Requirement: The action left of a stop
`left_action` SHALL give the default action of the class, or `wait` when the action taken is that default.

#### Scenario: A repair that did not work
- **WHEN** the class is `types` and the job took `repair`
- **THEN** the action left is `wait`

#### Scenario: No action taken
- **WHEN** the class is `oom` and the job took no action
- **THEN** the action left is `raise_limit`

### Requirement: A local thread or process start failure is an infrastructure stop
The stop classifier SHALL give `ci_infra` to a stop whose error text names a failed thread or process start of a local command, such as `unable to create threaded lstat`, `fork failed` or `pthread_create`, and SHALL NOT give `provider` to it. Its rule SHALL come before the provider rule, and SHALL NOT match the bare words `Resource temporarily unavailable`.

#### Scenario: The git thread start failure is an infrastructure stop
- **WHEN** a test calls `classify_failure` with the text `git add -A failed: unable to create threaded lstat: Resource temporarily unavailable`
- **THEN** the class is `ci_infra`

#### Scenario: A fork failure is an infrastructure stop
- **WHEN** a test calls `classify_failure` with the text `git add -A failed: fork failed: Resource temporarily unavailable`
- **THEN** the class is `ci_infra`

#### Scenario: A cannot fork failure is an infrastructure stop
- **WHEN** a test calls `classify_failure` with the text `git add -A failed: cannot fork: Resource temporarily unavailable`
- **THEN** the class is `ci_infra`

#### Scenario: A worker thread spawn failure is an infrastructure stop
- **WHEN** a test calls `classify_failure` with the text `OS can't spawn worker thread: Resource temporarily unavailable (os error 11)`
- **THEN** the class is `ci_infra`

#### Scenario: A provider fault stays a provider stop
- **WHEN** a test calls `classify_failure` with the text `provider returned 429: temporarily unavailable`
- **THEN** the class is `provider`

### Requirement: A refused workflow file is a plan defect
`classify_failure` SHALL give the class `plan_defect` to a text that holds the refusal "is a workflow file that the plan does not name" of `publish`. Its default action SHALL be `amend`, and the class SHALL NOT be in the infra classes.

#### Scenario: The stop of #7654
- **WHEN** the text is "PublishRefusedError: The patch is refused: `.github/workflows/image-scan-pr.yml` is a workflow file that the plan does not name"
- **THEN** the class is `plan_defect`, the action left is not `retry`, and `plan_defect` is not in `INFRA_CLASSES`

### Requirement: An urgent item has a short wait
The module `failure.py` SHALL hold `URGENT_RETRY_CLASSES`, the classes `provider`, `ci_infra` and `spend_limit`, and `URGENT_RETRY_AFTER`, 5 minutes. `retry_after` SHALL take the Priority of the item and SHALL return `URGENT_RETRY_AFTER` for a class of `URGENT_RETRY_CLASSES` when that Priority is in `CONST_ROADMAP_URGENT_PRIORITIES`, and the value of `RETRY_AFTER` otherwise.

#### Scenario: The three classes of an urgent item
- **WHEN** a test calls `retry_after("provider", priority="P0")`, `retry_after("ci_infra", priority="P1-High")` and `retry_after("spend_limit", priority="P1-High")`
- **THEN** each call returns 5 minutes

#### Scenario: The other classes of an urgent item
- **WHEN** a test calls `retry_after("parser", priority="P0")` and `retry_after("plan_defect", priority="P0")`
- **THEN** the calls return 6 hours and 1 hour

#### Scenario: An item that is no urgent item
- **WHEN** a test calls `retry_after("provider")`, `retry_after("provider", priority=None)` and `retry_after("provider", priority="P2-Medium")`
- **THEN** each call returns 1 hour

#### Scenario: A record with no class
- **WHEN** a test calls `retry_after(None, priority="P0")`
- **THEN** the call returns 5 minutes, because the record waits as `ci_infra`

### Requirement: An error of the workspace gives the run a class
When a `WorkspaceError` or an `OSError` stops the agent run of an implement, fix-checks or stage job, the agent phase SHALL end with a result and not with an exception. The report of an implement or fix-checks run SHALL hold the type and the text of the error and the class `ci_infra`. The outcome of a stage run SHALL hold the end `ci_infra`, or `setup` before the agent is ready, and the log SHALL hold the type and the masked text of the error.

#### Scenario: The host has no free file descriptor
- **WHEN** the workspace raises `OSError` with `Too many open files`, or `WorkspaceUnavailableError`, in a `shell` call of the implement agent
- **THEN** the report holds the class `ci_infra` and the name of the error, and the model got 1 request

#### Scenario: The host refuses to start a process
- **WHEN** the workspace raises `BlockingIOError` with `Resource temporarily unavailable` in a `shell` call of the implement agent
- **THEN** the report holds the class `ci_infra`, and not `provider`

#### Scenario: The same error in a stage run
- **WHEN** the workspace raises `OSError` in a tool call of the stage agent
- **THEN** the agent phase writes an outcome with the end `ci_infra`, and the log names the error

### Requirement: An outage of GitHub is a network failure
`failure_class_of` SHALL give `network` for a `GitHubUnreadError` whose `is_outage` is true, also when `CLASS_BY_EXCEPTION` gives its parent another class. A GitHub answer of HTTP 5xx, and a request that gets no answer, SHALL set `is_outage` after the retries. An answer that a new try cannot change, such as a listing past its page cap, SHALL NOT set it. `network` SHALL be in `INFRA_CLASSES`, and the `split` row SHALL count it as no size cause.

#### Scenario: A read that GitHub answers with 503
- **WHEN** GitHub answers a read with HTTP 503 after each retry, in the session or in `gh`
- **THEN** the class is `network`, and 4 such rounds in a row suspend no row

#### Scenario: A listing past its page cap
- **WHEN** a listing still has a next page after its page cap
- **THEN** the class is `ci_infra`, and the rounds count toward the suspension of the row
