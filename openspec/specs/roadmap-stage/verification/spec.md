# roadmap-stage/verification Specification

## Purpose
The verification pass that follows the gates of a plan: the defect types of a finding, the repair rounds, the tools of the verifier, and the Jev screen that can skip the model review.

## Requirements

### Requirement: A verification pass follows the gates
When the caller gives a verifier, the planner SHALL run one verification for each plan after the plan passes `check_proposal` and `validate_change`, and before the job opens the draft pull request. The verifier SHALL be an agent of the task `ai.tasks.stage_review` with the read-only tools of the toolset `roadmap.stage.toolset`. Its request SHALL hold the issue, the plan and the capped start of each file that the plan cites. The pass SHALL NOT merge a pull request or mark one ready.

#### Scenario: A plan that passes the gates
- **WHEN** a plan passes the gates and the verifier finds nothing
- **THEN** the verifier runs once with a request that holds the issue, the plan and the cited files, and no message of the planner, and the job opens the draft pull request

#### Scenario: A long cited file
- **WHEN** a plan cites a file with more tokens than `CONST_ROADMAP_STAGE_VERIFY_FILE_MAX_TOKENS`
- **THEN** the request holds only the first tokens of that file

#### Scenario: A plan that fails the gates
- **WHEN** the gates refuse a plan twice
- **THEN** the verifier gets no request

#### Scenario: No pull request is merged or marked ready
- **WHEN** the pass ends with findings
- **THEN** the draft pull request stays a draft and the job makes no merge call

### Requirement: A finding has one of the nine defect types
A verification reply SHALL hold findings, and each finding SHALL have a `type` that is one of `missing_path`, `false_premise`, `spec_delta_wrong`, `verify_form`, `task_order`, `criterion_dropped`, `ignores_existing_code`, `contrived_test` and `other`, a place, a problem and a quote. The prompt of the pass SHALL name the same nine types.

#### Scenario: An unknown type
- **WHEN** the verifier names a finding type outside the nine types on both tries
- **THEN** the item stops with the class `StructuredOutputValidationError` and the job opens no pull request

#### Scenario: The prompt and the schema agree
- **WHEN** the prompt of the pass is read
- **THEN** it names each of the nine types and no other type

### Requirement: An evidence-backed finding returns the plan for the set repair rounds
A finding of the severity `blocker` or `major` and of an open type (`OPEN_TYPES`) that quotes its input or a tool answer of the run, on a place of the plan or the issue, SHALL return the plan to the planner with each open finding of the round as the problem. The revision SHALL pass the gates and the review again, at most `roadmap.stage.verify_repair_rounds` times (two by default), and for each extra round of the extension.

#### Scenario: A false premise with a quote
- **WHEN** the verifier returns a major `false_premise` finding whose quote is in the issue
- **THEN** the planner gets a second request with the finding as `problem` and the first plan as `previous`, and the job opens the draft pull request with the revised plan

#### Scenario: A quote that is not in the input
- **WHEN** the verifier returns a major `false_premise` finding whose quote is in none of the issue, the plan, the cited files and the tool answers of the run
- **THEN** the planner gets no second request and the finding goes into the comment

#### Scenario: The revised plan has a finding too
- **WHEN** the first revised plan gets a major `missing_path` finding with a quote
- **THEN** the planner gets a second repair request with the finding as `problem`

#### Scenario: A task order finding returns the plan
- **WHEN** the verifier returns a major `task_order` finding whose quote is in the plan
- **THEN** the planner gets a second request with the finding as `problem`

#### Scenario: A quote from a tool answer
- **WHEN** the verifier reads a line past the cap of a cited file with a tool, and returns a major `ignores_existing_code` finding that quotes that line
- **THEN** the planner gets a repair request with the finding as `problem`

#### Scenario: A place that the plan does not hold
- **WHEN** the verifier returns a major `false_premise` finding whose quote is in the issue and whose place is a key that the plan does not have
- **THEN** the planner gets no second request and the finding goes into the comment

### Requirement: Other findings go into the comment
The job SHALL list each finding that does not return the plan in the comment that names the draft pull request, with its type, place, problem and quote. The text of a finding SHALL be on one line, with a handle, a link or a reference to another repository in a code span. The job SHALL open the draft pull request.

#### Scenario: A contrived test finding
- **WHEN** the verifier returns a minor contrived_test finding
- **THEN** the comment lists the finding and the draft pull request is open

#### Scenario: No finding
- **WHEN** the verifier returns no finding
- **THEN** the comment holds no findings section

### Requirement: The verification prompt names the missing path of a needed file
The verification prompt `src/devops_cli/ai/tasks/roadmap_stage_verify.md` SHALL name `missing_path` for a code change that needs a file that the plan does not change, and SHALL keep the type for a file that does not exist and that no earlier group creates.

#### Scenario: The prompt names the missing path type
- **WHEN** The verification prompt `src/devops_cli/ai/tasks/roadmap_stage_verify.md` is read.
- **THEN** The prompt states that a code change that needs an unchanged file is a `missing_path` finding.

#### Scenario: The prompt keeps the absent-file case
- **WHEN** The verification prompt `src/devops_cli/ai/tasks/roadmap_stage_verify.md` is read.
- **THEN** The prompt states that a file that does not exist and that no earlier group creates is a `missing_path` finding.

### Requirement: The comment lists every finding of each repair round
After the last repair round, the plan SHALL keep each open finding of the last review, and the comment SHALL list every finding of each round.

#### Scenario: The second repair round still has a finding
- **WHEN** the plan still has a return finding after the second repair round
- **THEN** the planner makes no further request, the job keeps the draft with the label verdict/fix-plan, and the issue receives a comment with the findings

#### Scenario: The comment lists each repair round
- **WHEN** the verifier returns a return finding on each of the first two reviews, and no finding on the third
- **THEN** the planner makes two repair requests, and the comment of the item lists the two return findings

#### Scenario: A mixed first round
- **WHEN** the first review returns a false_premise, a spec_delta_wrong and a major contrived_test finding with quotes, and the second review finds nothing
- **THEN** the planner gets all three findings in problem, the comment lists all three, and no finding is open

### Requirement: The verifier reads the repository with the read-only tools
The verifier SHALL check the paths, the premise, the scope against the criteria, the task order, the spec delta and the verify commands of a plan with the read-only tools of the toolset of the run. It SHALL hold no tool that writes a file or runs a shell command. Each read of a verification run SHALL be recorded in the `RunTrace` of that run, and the comment of the staged item SHALL list each read with its path.

#### Scenario: The tool set of the verifier
- **WHEN** a verification run is built for a checkout and a commit with the toolset `base`
- **THEN** its tools are exactly the nine read tools of the toolset `base`

#### Scenario: A read is listed in the comment
- **WHEN** the verifier reads `src/devops_cli/roadmap/stage/stage_verify.py` during a run
- **THEN** the trace of the item holds that read, and the comment of the staged item lists the path

### Requirement: The verification prompt separates a dropped criterion from a test-only group that delivers its criterion
The prompt of the verification pass SHALL define `criterion_dropped` for a criterion whose group changes only test files while no group of the plan changes the code or the data that the criterion needs, and SHALL say that a group which changes only test files and tests code of an earlier group is no `criterion_dropped`.

#### Scenario: The prompt names the test-only group
- **WHEN** The prompt of the verification pass is read.
- **THEN** The line of `criterion_dropped` names a group that changes only test files, names the earlier group that changes the code, and says that such a group is no `criterion_dropped`.

### Requirement: A Jev screen may skip the model review of a plan
The screen before the model review of a plan SHALL be the decision point `stage.verify_screen`, with its mode in `roadmap.decisions`. With the mode `on` and `ai.decision_model` set, the stage job SHALL ask the decision model nine yes/no questions about a digest of the input of the review in one request, and SHALL skip the review when no probability reaches its fitted cut. With any other mode or band, or with `ai.decision_model` empty, the review SHALL run.

#### Scenario: The setting is off
- **WHEN** the stage job reviews a plan and `stage.verify_screen` is not in `roadmap.decisions`
- **THEN** the reviewer runs and no request goes to the decision model

#### Scenario: No decision model is configured
- **WHEN** `stage.verify_screen` has the mode `on` and `ai.decision_model` is empty
- **THEN** the reviewer runs, no request goes to the decision model, and the counter `devops_cli_decision_point_total` has no series

#### Scenario: Mode on and the band continue
- **WHEN** the mode is `on` and every probability is under its cut
- **THEN** the reviewer is not called and the plan has no finding

#### Scenario: Mode on and a probability at its cut
- **WHEN** the mode is `on` and one probability is at or above its cut
- **THEN** the reviewer runs

#### Scenario: Mode shadow
- **WHEN** the mode is `shadow`
- **THEN** the reviewer runs, one counter point names the point, the resolver `model`, the band and the mode, and one decision record and one outcome record share an identifier and name the band and the result of the reviewer

### Requirement: The screen fails open
The screen SHALL run the review when the request to the decision model raises an error, times out or leaves a question unanswered, or when the digest holds a secret. It SHALL log the cause and count the resolver `fallback` with the band `none`.

#### Scenario: Jev fails
- **WHEN** the mode is `on` and the request to the decision model `typesafe/jev-1.14` fails with HTTP 503
- **THEN** the reviewer runs, one warning names the error, and the counter counts the resolver `fallback` with the band `none`

### Requirement: The cuts of the screen are fitted data
The cuts of the screen SHALL be read from `jev_screen_cuts.json`, which SHALL hold the Jev model, the day of the fit, the number of cases and the numbers of the check on the other half. The file SHALL have a cut for each question of the screen.

#### Scenario: The data file
- **WHEN** a test loads the cuts of the screen
- **THEN** each of the nine questions has a cut, and the file names the model and the cases of its fit

#### Scenario: MODIFIED of an unknown requirement
- **WHEN** a MODIFIED block names a requirement that the base spec does not hold
- **THEN** the block is unchanged and the validation problem still reaches the model

### Requirement: A refused revision of a repair round returns
A revision of a repair round that the checks refuse SHALL go back to the planner with the refused revision as `previous` and the problem as `problem`, as a refused first reply does: `roadmap.stage.gate_returns` times (default 3) for each repair round, and the extra return of the item when `roadmap-stage/returns` grants it (#4851). A revision that the checks accept SHALL cause no extra planner call. A revision that is a placeholder in every text SHALL end the item with no return.

#### Scenario: The first revision is refused and the second passes
- **WHEN** the checks refuse the first revision of a repair round and accept the second
- **THEN** the planner gets a third request with `previous` set to the refused revision and `problem` set to the problem of the checks, and the job stages the second revision

#### Scenario: The returns follow the setting
- **WHEN** `roadmap.stage.gate_returns` is 2 and the checks refuse each revision of a repair round with the same problem
- **THEN** the planner gets two returns for the round and no third

#### Scenario: The revision passes
- **WHEN** the checks accept the first revision of a repair round
- **THEN** the planner gets no return for the round

### Requirement: A revision that stays refused ends the item and is kept
When the checks refuse the revision of a repair round after its last return, the item SHALL fail with a text that names the review and the problem, the planner SHALL make no further request, and `<n>.refused.json` SHALL hold each refused reply of the item with its problem, the refused revisions included.

#### Scenario: Both revisions are refused
- **WHEN** the checks refuse the revision and each returned revision of a repair round
- **THEN** the item fails, the planner has made five requests, and the failure text holds the problem of the last refusal

#### Scenario: The file holds the earlier replies
- **WHEN** the checks refuse the first reply, accept the reply after the return, and refuse each revision of the repair round
- **THEN** the file `1.refused.json` holds the refused first reply and each refused revision, each with its problem

### Requirement: Every open finding returns the plan to the planner
Each open finding of a review SHALL return the plan to the planner while a repair round remains, with each open finding of the review in `problem`. An open finding is a finding of the severity `blocker` or `major` (`OPEN_SEVERITIES`) that is a quoted finding of an open type (`OPEN_TYPES`), or a finding that reports a placeholder that the request holds. `OPEN_TYPES` SHALL hold the nine types that `VERIFY_TYPES` names, so the severity alone decides whether a finding returns the plan.

#### Scenario: A quoted dropped criterion finding returns the plan
- **WHEN** the verifier returns a major criterion_dropped finding whose quote is in the issue, and the review of the revised plan finds nothing
- **THEN** the planner gets a second request with the finding in problem and the first plan as previous, and the staged change holds the revised plan and no open finding

#### Scenario: A quoted spec delta finding returns the plan
- **WHEN** the verifier returns a major spec_delta_wrong finding whose quote is in the issue, and the review of the revised plan finds nothing
- **THEN** the planner gets a second request with the finding in problem, and the staged change holds no open finding

#### Scenario: A placeholder finding returns the plan
- **WHEN** the verifier returns a major finding that reports a placeholder that the issue holds, and the review of the revised plan finds nothing
- **THEN** the planner gets a second request with the finding in problem, and the staged change holds no open finding

#### Scenario: An other finding with a quote returns the plan
- **WHEN** the verifier returns an `other` finding of severity `major` whose quote is in the input
- **THEN** the finding is open, and returns the plan to the planner

### Requirement: The planner prompt tells how to fix a returned finding
The planner prompt `src/devops_cli/ai/tasks/roadmap_stage_change.md` SHALL say that `problem` can list the open findings of a model review, and SHALL tell the planner how to fix a `criterion_dropped` finding and a `spec_delta_wrong` finding.

#### Scenario: The planner prompt tells how to fix the two types
- **WHEN** the planner prompt `src/devops_cli/ai/tasks/roadmap_stage_change.md` is read
- **THEN** it names the open findings of a model review, `criterion_dropped` and `spec_delta_wrong` in the text that explains `problem`

### Requirement: The repair rounds of the review are a setting with a hard ceiling
The setting `roadmap.stage.verify_repair_rounds` SHALL set the repair rounds of the model review, with a default of 2. The setting `roadmap.stage.verify_repair_rounds_ceiling` SHALL set the most repair rounds of an item, with a default of 4. The settings load SHALL refuse a value of `verify_repair_rounds` above `verify_repair_rounds_ceiling` with an error that names both settings, and a value of either setting above 16, 4 times the default of the ceiling.

#### Scenario: The setting sets the rounds
- **WHEN** `roadmap.stage.verify_repair_rounds` is 1 and each review returns the plan
- **THEN** the planner gets 2 requests and the verifier gets 2 requests

#### Scenario: A value over the ceiling
- **WHEN** the settings load reads `roadmap.stage.verify_repair_rounds` of 5 with no ceiling set, or of 17
- **THEN** the load fails with an error that names `verify_repair_rounds`

### Requirement: One more repair round follows while a review fixes more findings than it adds
After the last repair round of the setting, the stage SHALL start one more round only while the last review marked more earlier findings `gone` than it opened new findings, with no model call. No item SHALL get more repair rounds than `roadmap.stage.verify_repair_rounds_ceiling`, and no round SHALL start after the Service stops. Each round past the setting SHALL log `stage review extended:` with the round and the counts of fixed and added findings.

#### Scenario: A review fixes an earlier finding after the last round
- **WHEN** the setting is 2, the first review opens 3 findings, the second review marks each of them `holds`, the third review marks one `gone` and opens no new finding, and the fourth review marks each finding `gone`
- **THEN** the planner gets 4 requests, the staged change holds no open finding, the job logs one `stage review extended:` line with `round=3 fixed=1 added=0`, and the result line counts 4 review runs

#### Scenario: A review fixes as many findings as it adds
- **WHEN** the setting is 2, the first review opens 3 findings, the second review marks one `gone`, and the third review marks one `gone` and opens 1 new finding in the changed text
- **THEN** the planner gets 3 requests, the staged change holds 2 open findings, and the job logs no `stage review extended:` line

#### Scenario: No round past the ceiling
- **WHEN** the setting is 2 and each later review marks one earlier finding `gone` and opens no new finding
- **THEN** the planner gets 1 + `roadmap.stage.verify_repair_rounds_ceiling` requests: 5 at the default ceiling, and 7 when the ceiling is 6

#### Scenario: No round in a drain
- **WHEN** the Service stops during the first review, and the review returns the plan
- **THEN** no repair round starts, the planner gets 1 request, and the item ends with the stop

### Requirement: A later review gets the earlier open findings and the answer
A review that follows a repair SHALL get, beside the issue, the plan and the files, the key `earlier`, which holds each open finding of the review before it with its `number`, `type`, `where`, `problem` and `quote`, and the key `answer`, which holds each block of lines of the plan that the revision added or changed. The task prompt `roadmap_stage_verify_later.md` SHALL follow the prompt of the pass in such a review.

#### Scenario: The request of a repair round
- **WHEN** the first review opens a `false_premise` finding, and the planner answers a revision that changes the `why` of the plan
- **THEN** the second request of the verifier holds the finding in `earlier` with the number 1, and `answer` holds the new `why`

### Requirement: A later review gives a verdict for each earlier finding
The reply of a later review SHALL give one verdict, `holds` or `gone`, for each earlier finding, and the new findings. An earlier finding that the reply marks `holds`, gives no verdict, or reports again as a new finding SHALL stay open. Any other earlier finding that it marks `gone` SHALL be fixed.

#### Scenario: A verdict closes a finding
- **WHEN** the first review opens one finding and the review of the revision marks it `gone` and opens no new finding
- **THEN** the staged change holds no open finding

#### Scenario: No verdict keeps a finding
- **WHEN** the first review opens two findings and the review of the revision gives a verdict only for the first, `gone`
- **THEN** the second finding stays open

#### Scenario: Two verdicts keep a finding
- **WHEN** the review of the revision marks one earlier finding both `gone` and `holds`
- **THEN** the finding stays open

### Requirement: The first review of a plan sends the bounded requirement text
The first review of a plan SHALL get no `earlier` and no `answer` key, the reply schema with only `findings`, and the prompt of the pass with no text of a later review. Its request SHALL hold the bounded requirement text of the stage context in `requirements`. So the golden set of the verify eval, which scores a first review, keeps its request.

#### Scenario: The first review sends its request
- **WHEN** the first review of a plan sends its request
- **THEN** the request holds only `number`, `title`, `body`, `plan`, `files` and `requirements`, and the instructions are the prompt of the pass and the rules of the tools

#### Scenario: The first review does not change
- **WHEN** the first review of a plan sends its request
- **THEN** the request holds only `number`, `title`, `body`, `plan` and `files`, and the instructions are the prompt of the pass and the rules of the tools

### Requirement: A later review opens a new finding only in changed text
A new finding of a later review SHALL be open only when it is open by the rules of an open finding and its quote, with white space folded, is in a block of `answer`. A new finding on a text that the revision did not change SHALL be advice, which the comment lists. The step SHALL take the blocks of `answer` from a `difflib` diff of the lines of the plan before the repair and of the revision, so a line that the revision moves is changed text.

#### Scenario: A new finding on unchanged text
- **WHEN** a later review opens a `false_premise` finding whose quote is in the issue, and the revision did not change that text
- **THEN** the finding is advice, and it returns no plan

#### Scenario: A new finding on changed text
- **WHEN** a later review opens a `false_premise` finding whose quote is in a line of the plan that the revision added
- **THEN** the finding is open

### Requirement: A finding names its place in the plan or the issue
Each finding of the verification reply SHALL name its place in `where` with a `part` and a `section`. The part SHALL be one of `proposal`, `design`, `tasks`, `spec` and `issue`. The section SHALL be a key or a text of the proposal or the design, the number of a task group, the name of a requirement of the spec delta with its capability in `capability`, or a text of the issue. The comment line of a finding SHALL show the part, the capability when it has one, and the section in brackets.

#### Scenario: A dropped criterion names the criterion of the issue
- **WHEN** the review returns a `criterion_dropped` finding whose part is `issue` and whose section and quote are the text of an acceptance criterion of the issue
- **THEN** `open_findings` returns the finding

#### Scenario: The place in a comment line
- **WHEN** the comment lists a `spec_delta_wrong` finding on the requirement `A release keeps a Status` of `roadmap-item-claim`
- **THEN** its line starts with "- `spec_delta_wrong` at spec roadmap-item-claim (A release keeps a Status): "

### Requirement: A finding on a place that the plan does not hold is advice
A finding whose place the plan or the issue of the request does not hold SHALL be advice, whatever its type and its quote. A text of a tool answer SHALL NOT make a place that the plan holds. In a later review, the rule SHALL apply to each new finding on the revision, and an earlier finding that the review marks `holds` SHALL stay open with its place.

#### Scenario: A finding on a requirement that the plan does not hold
- **WHEN** the review of the plan of pull request #5350 at head ccfbab2e9586, whose spec delta changes three requirements of `roadmap-item-claim`, returns a `spec_delta_wrong` finding on a fourth requirement with a quote from a `read_spec` answer
- **THEN** `open_findings` returns no finding

#### Scenario: A finding on a requirement of the plan
- **WHEN** the review of the same plan returns a `spec_delta_wrong` finding on the requirement `A release keeps a Status that a job did not set` of `roadmap-item-claim` with a quote of the plan
- **THEN** `open_findings` returns the finding

#### Scenario: A group that the plan does not hold
- **WHEN** the review of a plan with two task groups returns a `missing_path` finding on group 3 with a quote of the plan
- **THEN** `open_findings` returns no finding

#### Scenario: A later review opens a finding on a requirement that the revision does not hold
- **WHEN** a later review marks the earlier finding `gone` and opens a `spec_delta_wrong` finding whose quote is in a block of `answer` and whose place is a requirement that the spec delta of the revision does not hold
- **THEN** the finding is advice, the planner gets no third request, and the staged change holds the revision with no open finding

#### Scenario: An earlier finding that holds keeps its place
- **WHEN** a later review marks `holds` an earlier finding on group 2, and the revision has one group
- **THEN** the finding stays open

### Requirement: The place check reads a name in another form
A key of the proposal or of the design SHALL be a place of both parts. The check SHALL compare the words of a name, so a heading sign, a title after a group number, a scenario name or a cut requirement name SHALL keep the place. The capability of a place SHALL be empty or a capability name, as a spec delta writes it.

#### Scenario: A finding that names the design for a key of the proposal
- **WHEN** the review of case 2166 of the golden set returns a `false_premise` finding on `design` (`feasibility`) that quotes the first line of `feasibility`
- **THEN** `open_findings` returns the finding

#### Scenario: A place in another form of its name
- **WHEN** the review of case 2166 returns findings with a quote of the plan on `task 2.1`, on `Requirement: F401 re-import ceiling check` of `ci-gate-admission`, on `## Feasibility` and on `Rejected alternatives`
- **THEN** `open_findings` returns each finding

#### Scenario: A capability with a space
- **WHEN** a finding names the capability `roadmap item claim`
- **THEN** the finding fails the schema

### Requirement: A finding has a severity
Each finding of a verification reply SHALL have a `severity` that is one of `blocker`, `major`, `minor` and `nit`, the grades of the golden set. A reply with a finding with no severity, or with another severity, SHALL fail the schema. The prompt of the pass SHALL describe the four severities and SHALL say that only a `blocker` or a `major` finding can stop the plan. The comment line of a finding SHALL start with its severity.

#### Scenario: A finding with no severity
- **WHEN** a reply holds a finding with no `severity`, or with the severity `low`
- **THEN** the reply fails the schema

#### Scenario: The prompt names the severities
- **WHEN** the prompt of the pass is read
- **THEN** its line of `severity` names `blocker`, `major`, `minor` and `nit`, the values of the schema, and the prompt says that only a `blocker` or `major` finding can stop the plan

### Requirement: Only a blocker or a major finding is open
Only a finding of the severity `blocker` or `major` SHALL be open. The type SHALL NOT keep a finding out of the open set, so a major finding of the type `other` SHALL be open. A `minor` or a `nit` finding SHALL be advice: it SHALL return no plan, keep no draft with `verdict/fix-plan`, and go into the comment. A later review SHALL open a new finding by the same rule, and an earlier finding SHALL keep its severity.

#### Scenario: A minor finding with a quote
- **WHEN** the verifier returns a finding of the severity `minor`, whose quote is in the input and whose place the plan holds
- **THEN** the planner gets no second request, the draft pull request gets no `verdict/fix-plan`, and the comment lists the minor finding with the points that stop no draft

#### Scenario: A nit placeholder finding
- **WHEN** the verifier returns a finding with the severity `nit` that reports a placeholder that the plan holds
- **THEN** the finding is advice

#### Scenario: A minor new finding of a later review
- **WHEN** a later review marks the earlier finding `gone` and reports a `minor` finding whose quote is in a block of `answer`
- **THEN** the earlier finding is fixed, and the new finding is advice and no added finding

#### Scenario: A major finding of type other
- **WHEN** the verifier returns an `other` finding with the severity `major`, whose quote is in the input and whose place the plan holds
- **THEN** the finding is open, it returns the plan to the planner, and the draft pull request keeps `verdict/fix-plan`

### Requirement: A spec delta finding needs a scenario with no part that a test can assert
The prompt of the pass SHALL describe a `spec_delta_wrong` scenario defect as a scenario where no test can assert any part of its THEN, and SHALL grade a scenario with one part that no test can assert as `minor` when a test can assert the other parts.

#### Scenario: The prompt of the spec delta type
- **WHEN** the line of `spec_delta_wrong` of the prompt is read
- **THEN** it holds "a scenario where no test can assert any part of its THEN"

### Requirement: The verification prompt names a line that quotes no statement of its module
The verification prompt SHALL state that a line which names a type, a member or a module under `src/` and quotes no statement of its module is a `false_premise` finding.

#### Scenario: The prompt-rule test reads the rule
- **WHEN** The test `tests/roadmap/stage/test_roadmap_stage_prompt_rules.py` loads `src/devops_cli/ai/tasks/roadmap_stage_verify.md`
- **THEN** It finds the false-premise rule that names a line with no statement of its module.

### Requirement: A stopped verification run names its cause
The verification pass MUST map a stop of its agent run to a typed reason and a message that names the tool of a refused call, the tool of an offered call whose arguments break its schema, the limit that ended the tools, the output retry limit, or the text reply that pydantic-ai refuses. A call to a tool that the run offers MUST NOT give the reason `refused_tool_call`.

#### Scenario: A text reply that pydantic-ai refuses
- **WHEN** A scripted model replies in text that holds no findings and calls no output tool.
- **THEN** The run stops with the reason `text_reply` and a message that names the text reply.

#### Scenario: A tool call that the run does not offer
- **WHEN** A scripted model calls a tool that the run does not offer until the tools retry limit is spent.
- **THEN** The run stops with the reason `refused_tool_call`, the name of the tool and the retry limit that the run used.

#### Scenario: An offered tool gets arguments that break its schema
- **WHEN** A scripted model calls a tool that the run offers, with arguments that break the schema of the tool, until the tools retry limit is spent.
- **THEN** The run stops with the reason `tool_retries_exhausted`, the name of the tool and the retry limit that the run used, and the message does not say that the run does not offer the tool.

#### Scenario: A tool call holds arguments that are no JSON text
- **WHEN** A scripted model calls a tool that the run offers with arguments that are no JSON text, as when a gateway joins the arguments of two calls.
- **THEN** The run stops with the reason `invalid_arguments` and the name of the tool, and the message names the invalid arguments.

#### Scenario: The output retries are exhausted
- **WHEN** A scripted model gives an invalid findings reply until the output retry limit is spent.
- **THEN** The run stops with the reason `output_retries_exhausted` and a message that names the output retry limit that the run used.

#### Scenario: The budget is exhausted
- **WHEN** A scripted run reaches the tool-call limit.
- **THEN** The run stops with the reason `budget_exhausted` and the name of the limit.

### Requirement: A quote of the requirement text opens a finding
A finding of the review SHALL stay open when its quote, with white space folded, is in the requirement text that the request holds, and SHALL be advice when its quote is in none of the texts of the request.

#### Scenario: A finding that quotes a stated requirement
- **WHEN** A review finding quotes the text of a requirement that the stage context selected.
- **THEN** The finding is open and returns the plan, and the test asserts it.

#### Scenario: A finding that quotes a requirement outside the bound
- **WHEN** A review finding quotes a requirement that the stage context does not hold.
- **THEN** The finding is advice, and the test asserts it.

### Requirement: The verification prompt names the rejected alternatives
The stage verification prompt SHALL name the rejected alternatives of the plan and the false premise finding that a fact the repository contradicts requires.

#### Scenario: The verification prompt holds the rule
- **WHEN** A test reads the stage verification prompt
- **THEN** The text names the rejected alternatives and the false premise finding

### Requirement: Named pull request files at the merge commit
The stage verification input SHALL hold the changed files of each pull request that the issue body or a plan text names, read at the merge commit of that pull request.

#### Scenario: A named pull request is read at its merge commit
- **WHEN** The issue body names `pull request #3378`, and the pull request read returns merge commit `abc123`.
- **THEN** The verification input holds a `pull_requests` entry for `3378` with the commit `abc123` and a path-to-text map of the files that the pull request changed.

### Requirement: Only a named pull request number is read
The stage job SHALL read a pull request number only when the phrase `pull request #` or `PR #` names it, in the issue body or in the plan texts.

#### Scenario: A bare issue reference is not read
- **WHEN** The issue body holds `#3410` with no phrase before it and also holds `pull request #3378`.
- **THEN** The verification input holds an entry for `3378` and no entry for `3410`.

### Requirement: A pull request that cannot be read leaves the plan running
The stage job MUST record a named pull request that it cannot read at a merge commit as no entry in the verification input, and SHALL go on with the plan.

#### Scenario: A named pull request has no merge commit
- **WHEN** The issue body names `pull request #3378`, and the pull request read reports that it is not merged.
- **THEN** The verification input holds no `pull_requests` entry for `3378`, the pass still runs, and the plan is not stopped by the read.

### Requirement: A pull request quote is evidence
The verification pass MUST treat a quote from a named pull request file as a text of its input, so that a `false_premise` finding with that quote is open.

#### Scenario: A false-premise finding quotes a pull request file
- **WHEN** The verifier returns a `false_premise` finding of severity `major` whose `quote` is a line of a file that the #3378 pull request changed.
- **THEN** The finding is open, and the repair rounds return the plan to the planner.

### Requirement: Bounded pull request read
The verification input SHALL read no more than `CONST_ROADMAP_STAGE_VERIFY_MAX_FILES` files from a named pull request and SHALL cut each file to `CONST_ROADMAP_STAGE_VERIFY_FILE_MAX_TOKENS` tokens.

#### Scenario: A large pull request is bounded
- **WHEN** A named pull request changes more files than the maximum, and each file is longer than the token limit.
- **THEN** The input holds at most the maximum number of files, and each held file is cut to the token limit.

### Requirement: The prompt names the pull request files
The stage verification prompt SHALL name the `pull_requests` key and SHALL tell the model to check a claim against those files.

#### Scenario: The verification prompt is loaded
- **WHEN** The stage verification task loads `src/devops_cli/ai/tasks/roadmap_stage_verify.md`.
- **THEN** The prompt names `pull_requests`, its merge commit and its path-to-text map.

### Requirement: Regression case for #3410
The test suite MUST hold the #3410 claim, the literal `! git grep -n -F devops_cli.roadmap.stage src/ tests/`, and the recorded #3378 plan at merge commit `6c15a64a614941629669a181e3220ae8bc7e27d0`, which holds no move group.

#### Scenario: The #3410 claim is checked
- **WHEN** The test builds the verification input for the #3410 issue body with the recorded #3378 plan and its files, and a `false_premise` finding quotes the literal from a file that the #3378 pull request changed.
- **THEN** The input holds the #3378 file with the literal, the recorded #3378 plan holds no move group, and the finding is open.

### Requirement: The review prompt states the configured repair rounds
The stage review prompt (`roadmap_stage_verify_tools.md`) SHALL render the base repair-round count from `roadmap.stage.verify_repair_rounds` and the conditional extra-round ceiling from `roadmap.stage.verify_repair_rounds_ceiling`, leaving no unreplaced placeholder or hardcoded count.

#### Scenario: Default settings
- **WHEN** `agent_instructions` renders the stage review prompt with default settings
- **THEN** the rendered prompt contains `up to 2 repair rounds` and `up to 4 repair rounds in total`, and contains no unreplaced placeholder

#### Scenario: Configured base and ceiling counts
- **WHEN** `agent_instructions` renders the stage review prompt with `roadmap.stage.verify_repair_rounds` set to 4 and `roadmap.stage.verify_repair_rounds_ceiling` set to 5
- **THEN** the rendered prompt contains `up to 4 repair rounds`, `One more round can follow while a review fixes more findings than it adds`, and `up to 5 repair rounds in total`, and contains no `up to two repair rounds`
