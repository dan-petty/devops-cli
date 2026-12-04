# roadmap-stage-eval Specification

## Purpose
The golden set of the stage job: committed cases of plans with their known defects, a replay of them through the deterministic gates, and a live score of a chosen model, so a change of the stage prompt or of the checks has a baseline to beat.

## Requirements

### Requirement: The golden set holds the plans with their defects
The set SHALL hold one folder under `tests/fixtures/roadmap_eval/stage/` for each case: the issue text, the plan, the facts of the tree, and the known defects. It SHALL hold the 37 plans of 2026-11-01 and at least 3 `good` cases with no defect. A defect SHALL have a type from the shared enum, the review text with its evidence, and the gate that must refuse it: `paths`, `kind`, `pending` or `none`. A defect with the gate `none` and a type that a gate catches SHALL give a `reason`.

#### Scenario: The set loads
- **WHEN** the set is loaded
- **THEN** it holds at least 40 cases, at least 3 of them `good`, and each defect has one of the nine types

#### Scenario: A case that does not match the model
- **WHEN** a case folder has a defect with a type that is not in the enum
- **THEN** loading fails with an error that names the case

#### Scenario: A defect that no gate can judge says why
- **WHEN** the set is loaded
- **THEN** each defect of the types `ignores_existing_code`, `spec_delta_wrong`, `verify_form` and `task_order` that has the gate `none` has a `reason`, and each of them that has the gate `paths` holds the `message` of the problem

### Requirement: The replay fails when a gate stops refusing a known-bad plan
`devops roadmap eval stage --replay` SHALL run the recorded plan of each case through the gates `paths`, `kind` and `criteria`, with no model call and no git read. The gate `paths` SHALL be `check_proposal` with the capabilities of the case but the criteria rule, so it judges `missing_path`, `spec_delta_wrong` and `verify_form`. It SHALL exit 1 when a gate refuses no defect that names it, gives another path or message than the defect lists, or refuses a `good` plan. Otherwise it SHALL exit 0.

#### Scenario: Every gate refuses what it must
- **WHEN** the replay runs on the set
- **THEN** it exits 0 and prints, for each gate, the known defects and the defects it caught

#### Scenario: A gate stops refusing
- **WHEN** a plan of the set holds a missing path and the path is made a file of the recorded tree
- **THEN** the replay exits 1 and names the case and the gate

#### Scenario: A rule of the spec delta stops refusing
- **WHEN** the rule for a spec delta that the changed paths do not need refuses nothing
- **THEN** the replay exits 1 and names the case and the type `spec_delta_wrong`

#### Scenario: A good plan is refused
- **WHEN** a `good` plan is changed to name a path that its tree lacks
- **THEN** the replay exits 1 and names the case

### Requirement: A defect for a gate that does not exist yet is listed, not failed
A defect with the gate `pending` SHALL be listed with its type and the issue of the gate, and SHALL fail nothing, for a type in `PENDING_GATES`. A defect with the gate `none` SHALL be counted as judged by no gate. When a gate exists for the type of a `pending` defect, or no gate is planned for it, the replay SHALL fail and say to set the gate of the defect. The list of types that wait for a gate SHALL print only when a type waits.

#### Scenario: Pending defects
- **WHEN** the replay runs on the set
- **THEN** the output has no list of types that wait for a gate, and the exit code is 0

#### Scenario: A false premise is judged by no gate
- **WHEN** the replay runs on the set
- **THEN** the defects of the type `false_premise` are counted as judged by no gate, and the exit code is 0

#### Scenario: A gate arrives
- **WHEN** a `pending` defect has the type of a gate that exists
- **THEN** the replay exits 1 and says that the case file must name the gate

### Requirement: The live run scores the first reply of the model
`devops roadmap eval stage` SHALL plan each case with the stage planner, the model of the `stage` task or `--model`, and a checkout of the commit of the case. It SHALL judge the first reply with the gates, and print for each scored defect type the cases that have it, how many the model avoided, how many a gate caught, and the rate, with a total. It SHALL show no rate for a type that no gate judges, nor for the gate `kind`. It SHALL store the report as JSON under the data directory.

#### Scenario: A reply with a missing path
- **WHEN** the first reply of the model names a file that the checkout lacks, and the second reply is right
- **THEN** the case is `staged`, the first reply counts as caught by `paths` and not as avoided, and the report file holds the model name and the rows

#### Scenario: A reply that passes
- **WHEN** the first reply of the model passes both gates
- **THEN** the case counts as avoided for each type of its known defects that the live run scores

#### Scenario: The kind gate
- **WHEN** the score is printed
- **THEN** the `kind` row shows its count and no rate, since the client sends a reply that breaks the schema back unseen

#### Scenario: The model breaks the schema twice
- **WHEN** the model breaks the schema of the reply on both tries
- **THEN** the case ends `failed` and counts as neither avoided nor caught

#### Scenario: A model call fails
- **WHEN** the model call fails for a case
- **THEN** the case ends `failed`, counts as not avoided, and the command exits 1 after the other cases

### Requirement: The dry run makes no request
`devops roadmap eval stage --dry-run` SHALL make no request to a model or to git, and SHALL list the cases and the model calls a run makes. The command SHALL carry the dry-run class `request-plan`.

#### Scenario: The dry run
- **WHEN** the command runs with `--dry-run` and `--case` for one case
- **THEN** it exits 0, the model fake records no call, and the output names the case

### Requirement: A group holds the eval commands
The command group `devops roadmap eval` SHALL hold the golden-set commands. The command `stage` SHALL be one of them, with the options `--case`, `--model`, `--limit`, `--json`, `--dry-run`, `--replay` and `--no-toolbox`.

#### Scenario: The command is found
- **WHEN** the user runs `devops roadmap eval --help`
- **THEN** the output lists `stage`

### Requirement: The live run plans with the toolbox unless told not to
`devops roadmap eval stage` SHALL plan each case with the toolbox of the stage job. With `--no-toolbox` it SHALL plan each case with one model call and no tool. Both modes SHALL print the same table and store a report of the same shape, so two runs of one model compare.

#### Scenario: The default run
- **WHEN** a live run plans a case with a scripted model that calls `read_file` once and then answers
- **THEN** the model gets the tool, and the case counts as before

#### Scenario: Without the toolbox
- **WHEN** the run has `--no-toolbox`
- **THEN** the model gets one request with no tool, and the table has the same rows

### Requirement: The verify command scores the verification pass
`devops roadmap eval verify` SHALL run the verification pass on the plan of each case of the golden set as an agent with the read-only tools of the stage job, on the checkout of the commit of the case, with the model of the `stage_review` task or `--model`. It SHALL print the recall of the labeled defects (all, and the blocker and major ones), the recall for each type, and the count of findings on the `good` plans, and SHALL store the score as JSON under `.data/`.

#### Scenario: A finding on a good plan
- **WHEN** the verifier returns a finding for a case with the verdict `good`
- **THEN** the score counts one finding on good plans and no defect found

#### Scenario: The report is stored
- **WHEN** the command runs on the set
- **THEN** a JSON file under `.data/roadmap_eval/verify/` holds the model, the recall, the rows and the findings of each case

### Requirement: A finding matches one labeled defect of its type
The score SHALL match each finding to at most one labeled defect of the same type, the most serious defect first. The recall SHALL be the matched defects over the labeled defects.

#### Scenario: A finding that matches a defect
- **WHEN** the verifier returns one `false_premise` finding for a case that has two labeled `false_premise` defects and one `missing_path` defect
- **THEN** the score counts 1 of 3 defects found, 1 of 2 for `false_premise` and 0 of 1 for `missing_path`

### Requirement: The verify command fails on a failed call and has a dry run
The command SHALL end a case whose model call fails as `failed`, count it as no defect found, run the other cases, and exit 1. `--dry-run` SHALL make no request to a model or to git and SHALL list the cases and the one agent run for each. The command SHALL carry the dry-run class `request-plan`.

#### Scenario: A model call fails
- **WHEN** the model call fails for one case
- **THEN** that case ends `failed`, the other cases run, and the command exits 1

#### Scenario: The dry run
- **WHEN** the command runs with `--dry-run` and `--case` for one case
- **THEN** it exits 0, the model fake records no call, and the output names the case

### Requirement: The group lists the verify command
The command group `devops roadmap eval` SHALL list `verify`, with the options `--case`, `--model`, `--limit`, `--json`, `--dry-run`, `--cases`, `--source` and `--resume`.

#### Scenario: The command is found
- **WHEN** the user runs `devops roadmap eval --help`
- **THEN** the output lists `verify`

### Requirement: The replay counts the defects by type
The replay SHALL print, for each type of defect that the set holds, the defects a gate caught, the defects it missed, the defects that wait for a gate, the defects that no gate judges, and the total. It SHALL then print the share of all known defects that a gate judges, caught or missed. The JSON report SHALL hold the same counts and the number of defects judged and known.

#### Scenario: The counts by type
- **WHEN** the replay runs on the set
- **THEN** it prints a row for each type, with `verify_form` caught 4, missed 0 and judged by no gate 12, and the line `Defects that a gate judges: 64 of 299 (21%).`

#### Scenario: The counts as JSON
- **WHEN** the replay runs with `--json`
- **THEN** the report holds `defects` with `judged` 64 and `known` 299, and a row for each type

### Requirement: The golden set holds a case of the open-finding stop
The golden set SHALL hold a case recorded from #3174 whose plan carries a single group titled `placeholder`, and the replay SHALL report that case with its defect.

#### Scenario: The replay runs the recorded case
- **WHEN** The replay runs the case recorded from #3174.
- **THEN** The report lists the case with its placeholder group, and the test asserts the expected result.

### Requirement: The replay reads the search evidence from its case
The stage eval replay MUST read the negative-search evidence from the `search_evidence` mapping of its case and MUST run no git command.

#### Scenario: The replay judges a negative search
- **WHEN** The stage eval replay judges a plan with a negative-search verify command.
- **THEN** The replay reads the evidence from the case and runs no git grep.

### Requirement: The golden set holds the case of a refused and a kept negative search
The stage eval case MUST hold the move plan of the stage modules with its recorded search evidence and MUST assert the no-hit refusal, the refusal of the bare prefix `devops_cli.roadmap.stage.stage`, and the acceptance of the dotted prefix `devops_cli.roadmap.stage_`.

#### Scenario: The replay runs the case of the moved modules
- **WHEN** The stage eval replay runs the case of the move of the stage modules.
- **THEN** The replay reports the two refusals and the acceptance for the dotted prefix `devops_cli.roadmap.stage_`.

### Requirement: The live report states the tokens and the spend of the run
The JSON report and the printed score of a live run SHALL state the input tokens and the output tokens of the model calls of the run, and the spend in USD at the hosted price of the model. The spend SHALL be null in the report, and the printed score SHALL say that no price is known, when the price registry holds no price for the model.

#### Scenario: A priced model
- **WHEN** a live run of `claude-sonnet-5-5` ends
- **THEN** the report holds `usage` with the input tokens, the output tokens and a spend equal to the hosted price of those tokens, and the printed score has the line `Tokens: <in> in, <out> out.`

#### Scenario: A model with no price
- **WHEN** a live run of a model that has no price ends
- **THEN** the `spend_usd` of the report is null and the printed score says `Spend: no price for the model.`

### Requirement: The workflow document defines an acceptable stage score and the baseline
`docs/ROADMAP_WORKFLOW.md` SHALL define an acceptable stage score with a recall threshold of the blocker and major defects, a rule of no finding on the good plans and a share of live plans, and SHALL record the commands of the baseline run, the setting `ai.tasks.stage.model` and the work that waits for the baseline.

#### Scenario: The workflow document states the threshold
- **WHEN** a test reads the stage measurement section of `docs/ROADMAP_WORKFLOW.md`
- **THEN** it holds the recall threshold, the rule for the good plans of the golden set and the share of live plans

#### Scenario: The workflow document names the baseline procedure
- **WHEN** a test reads the stage measurement section
- **THEN** it names `eval stage` with `--no-toolbox`, `eval verify`, `ai.tasks.stage.model` and the parked items #3066 and #3060

### Requirement: The verify run is the pass of the stage job
The run SHALL give the agent the OpenSpec tool that the stage job gives `read_spec` and the context window of the task `stage_review`, and `--model` SHALL keep the other settings of that task.

#### Scenario: A run reads a spec
- **WHEN** the verifier calls `read_spec` in a run
- **THEN** the tool answers from the specs of the checkout of the case

#### Scenario: The model option keeps the task
- **WHEN** the command runs with `--model` and the task `stage_review` sets a provider
- **THEN** the review runs on that provider with the model of the option

### Requirement: The verify report states the recall floor
The report SHALL state the recall floor `CONST_ROADMAP_VERIFY_RECALL_FLOOR` and whether the recall of the blocker and major defects meets it.

#### Scenario: The report states the floor
- **WHEN** the command runs on the set
- **THEN** the report states the floor of 90 percent of the blocker and major defects and whether the recall of those defects reaches it

### Requirement: The golden set holds a test-only group that delivers its criterion and the same plan without the code
The golden set SHALL hold the merged plan of #3410 as a `good` case, and a reviewed case whose plan is the same plan without the group that adds the field of the case model. The reviewed case SHALL hold one `criterion_dropped` defect with the gate `none` and a `reason`. In both plans the group that adds the case of a move of the stage modules SHALL change only test files and fixture files.

#### Scenario: The replay lists the dropped criterion
- **WHEN** The stage eval replay runs the reviewed case of #3410.
- **THEN** The report lists one `criterion_dropped` defect with the gate `none`, and no gate refuses the plan.

#### Scenario: The good twin passes every gate
- **WHEN** The stage eval replay runs the good case of #3410.
- **THEN** Every gate accepts the plan, and the case is the twin of the reviewed case.

#### Scenario: The two plans differ by one group
- **WHEN** The groups of the two plans are compared.
- **THEN** The reviewed plan holds the groups of the good plan except the group that changes `src/devops_cli/roadmap/stage/stage_eval_cases.py`.

### Requirement: A case that holds no commit is left out and named
A case with the commit `NO_COMMIT`, forty zeros, as its `base_commit` holds no commit, as the change of its plan was never merged as that plan. `devops roadmap eval verify` and `devops roadmap eval stage` SHALL leave such a case out of a live run and of a dry run, by one shared rule that reads no git. The text report and the JSON report (`left_out`) SHALL name each left-out case. A left-out case SHALL NOT count in the cases, in the labeled defects, in the score or in the exit code.

#### Scenario: The verify command leaves a case out
- **WHEN** `devops roadmap eval verify` runs on a set of one case with a commit and one case with `NO_COMMIT`, and the model finds the defect of the first case
- **THEN** the command exits 0, the model gets one call, the report counts one case and the defects of that case only, and the text and the JSON name the left-out case

#### Scenario: The stage command leaves a case out
- **WHEN** `devops roadmap eval stage` runs on the same set
- **THEN** the command exits 0, the score counts one case, and the text and the JSON name the left-out case

#### Scenario: The dry run leaves a case out
- **WHEN** either command runs with `--dry-run` on a set that holds a case with `NO_COMMIT`
- **THEN** the output lists the model calls of the other cases only, names the left-out case, and makes no request

### Requirement: A run with no case to check out fails, and the replay keeps every case
When the selection holds no case with a commit, the command SHALL exit 1 and name the cases. `devops roadmap eval stage --replay` reads no git and SHALL keep every case.

#### Scenario: Nothing is left to run
- **WHEN** `--case` picks only a case with `NO_COMMIT`
- **THEN** the command exits 1 and names the case

#### Scenario: The replay keeps the case
- **WHEN** `devops roadmap eval stage --replay` runs with `--case` for a case with `NO_COMMIT`
- **THEN** the replay runs the case and exits 0

### Requirement: A commit that git cannot check out ends its case and not the run
When git cannot check out the `base_commit` of a case in the live run of `devops roadmap eval stage`, the case SHALL end `failed` with the git error as its reason. The other cases SHALL run, the report SHALL be stored, and the command SHALL exit 1.

#### Scenario: A repository without the commit
- **WHEN** a live run has two cases, and the repository lacks the commit of the first
- **THEN** the first case ends `failed`, the second case is staged, the report is stored with both outcomes, and the command exits 1

### Requirement: The golden set holds the incident plan
The golden set SHALL hold the plan of pull request #3305 as a case whose `issue` is 3264.

#### Scenario: The incident case loads
- **WHEN** `load_cases` reads `tests/fixtures/roadmap_eval/stage` at the commit that holds the case
- **THEN** the cases hold a case whose `issue` is 3264 and whose `pull` is 3305

#### Scenario: The note names the claim
- **WHEN** the case of pull request #3305 is read
- **THEN** one note of the case holds the text `kind: placeholder`

#### Scenario: The incident case passes every gate
- **WHEN** `replay_all` runs on the case of pull request #3305
- **THEN** `report.failures` is an empty list

### Requirement: The replay reports a plan that leaves out the prompt reply key
The golden set SHALL hold a case whose plan adds a field to `StageProposal` and changes no reply key of the prompt, and the replay SHALL report that defect as caught by the `prompt_keys` gate.

#### Scenario: Recorded missing prompt key
- **WHEN** The replay runs the gates on a case with a `prompt_key_missing` defect whose gate is `prompt_keys`.
- **THEN** The replay reports the defect as caught, and a gate stops it when the gate no longer refuses the plan.

#### Scenario: A plan that names the reply key
- **WHEN** The replay runs the gates on a `good` case whose plan adds a field to `StageProposal` and changes the prompt with the reply key.
- **THEN** The `prompt_keys` gate finds no problem, and the replay reports no failure.

### Requirement: The replay of the golden set runs once per test module
The eval gate test module SHALL compute the replay of the golden set once in a module-scoped fixture, and SHALL give each case of the set its own parametrized test item.

#### Scenario: One item for each case
- **WHEN** A test reads the parametrize mark of the case test in the eval gate test module
- **THEN** The mark's values are the list that load_cases returns, so pytest collects one item for each case.

#### Scenario: The report tests share one replay
- **WHEN** A test reads the source of the eval gate test module
- **THEN** The whole-set replay_all call sits in the module-scoped fixture, and no report test calls replay_all itself.

### Requirement: The golden set holds a plan whose read claim its trace does not support
The golden set SHALL hold a replay case from #3205 or #3237 whose facts give a trace of zero calls, and the replay SHALL refuse its unsupported read claim.

#### Scenario: The replay refuses the case
- **WHEN** `devops roadmap eval stage --replay` runs on the golden set.
- **THEN** The case is present, and the `paths` gate refuses its unsupported read claim.

### Requirement: The golden set records the reference hits of a case
The `facts.json` of a stage case SHALL hold a `references` list: the paths of the files that hold the old path or the dotted name of a moved module. A case with no `references` key SHALL read an empty list, so its verdict stays as it is. `PlanUnderTest` SHALL hold the recorded paths, and the `paths` gate SHALL pass them to `check_proposal` as its reference hits.

#### Scenario: Recorded hits reach the plan
- **WHEN** the replay loads a case whose `facts.json` holds two reference paths
- **THEN** `PlanUnderTest.of_case` holds the same two paths in its `references` field

#### Scenario: The check receives the hits
- **WHEN** the replay runs the `paths` gate on a case with two recorded reference paths
- **THEN** `check_proposal` receives the same two paths as its reference hits

#### Scenario: An existing case replays as before
- **WHEN** the replay runs the whole golden set with a case that has no `references` key
- **THEN** that case reads an empty list and the report lists no failure for it

### Requirement: The golden set holds a missed reference hit
The golden set SHALL hold a case that moves a module and leaves a string literal of the old name in `tests/`, with one `missing_path` defect that names the test file and the gate `paths`.

#### Scenario: The replay catches the missed reference
- **WHEN** the replay runs the new case
- **THEN** the `paths` gate refuses the plan and the report marks the defect `caught`

### Requirement: The live report counts the degenerate cases
The live run SHALL end a case with the outcome `degenerate` when the stage planner stops it on a reply that is a placeholder in every text, and the report SHALL show the count of such cases in the line of how the cases ended, `0` when there are none.

#### Scenario: A reply of placeholders
- **WHEN** the model answers a case with `x` or `placeholder` in every text of the plan
- **THEN** the case ends `degenerate` after one model call, and the report shows `degenerate 1`

#### Scenario: A run with no such reply
- **WHEN** the live run finishes and no reply is a placeholder in every text
- **THEN** the report shows `degenerate 0`

### Requirement: A labelled set holds the cases of the Jev completeness check
The folder `tests/fixtures/roadmap_eval/completeness/` SHALL hold at least 30 cases with at least 10 of each label, `complete` and `incomplete`. A case SHALL hold `case.json` (label, kind, criteria, source) and `draft.diff`. An incomplete case SHALL be a plan with a dropped criterion, or a complete diff from which one hunk is removed and named in `removed`.

#### Scenario: The set loads
- **WHEN** the committed set is loaded
- **THEN** it holds at least 30 cases with at least 10 of each label, and the diff of each case fits `CONST_ROADMAP_JEV_MAX_DIFF_TOKENS`

#### Scenario: A removed-hunk case
- **WHEN** a case names a removed hunk
- **THEN** the diff of its complete twin holds the hunk and the diff of the case does not

### Requirement: The command scores the check and decides on the switch
`devops roadmap eval completeness` SHALL send one request to Jev for each case and print the recall of the incomplete drafts, the false holds, and the spend. It SHALL store a JSON report with the probability of each criterion. It SHALL say that the switch stays off when the false holds exceed `CONST_ROADMAP_JEV_EVAL_MAX_FALSE_HOLD_RATE` or the set is too small. With `--dry-run` it SHALL send no request.

#### Scenario: A run
- **WHEN** the command runs on a set with Jev answering
- **THEN** it sends one request for each case, prints the recall and the false holds, and stores the report

#### Scenario: A dry run
- **WHEN** the command runs with `--dry-run`
- **THEN** it lists the requests and sends none

### Requirement: The screen eval scores the cascade on two fixed halves
`devops roadmap eval screen` SHALL ask Jev the questions of the screen about each case of the golden set, read stored runs of the reviewer alone, fit the cuts on one half of `split.json` and score them on the other, and repeat with the halves swapped. It SHALL print, for each fit, the skipped reviews, the serious defects of the reviewer that the cascade loses, the false clears, the oracle and the cost of a plan with and without the screen. It SHALL call no reviewer.

#### Scenario: A cleared case with a serious defect
- **WHEN** the reviewer alone found a serious defect in a case and the cuts clear that case
- **THEN** the report counts the defect as lost and says that the bar is not met

#### Scenario: The oracle
- **WHEN** the reviewer alone found no serious defect in some cases
- **THEN** the report gives their number as the most reviews that any screen can skip with no loss

### Requirement: The screen eval makes no request when asked not to
With `--dry-run`, and with `--from` an earlier report, `devops roadmap eval screen` SHALL make no request to Jev.

#### Scenario: Dry run
- **WHEN** `devops roadmap eval screen --dry-run` runs
- **THEN** the output names one request for each case and no request is made

### Requirement: The verify command stores each case when it ends
`devops roadmap eval verify` SHALL write its report to the file under `.data/roadmap_eval/verify/` at the start of the run and again when each case ends, and SHALL name the file when the run starts. A stop of the run SHALL leave the cases that ended in the file.

#### Scenario: A stop in the third case
- **WHEN** the run of three cases stops in the third case
- **THEN** the store got the score of no case, then of the first case, then of the first two cases

### Requirement: Each write leaves a complete report
Each write of the report SHALL replace the whole file atomically, so the file is always a complete report that lists the cases that ended, with their findings.

#### Scenario: The file after the first case
- **WHEN** a test reads the report file while the second case runs
- **THEN** the file parses as JSON and lists the first case with its findings

### Requirement: Rejected credentials keep the cases that ended
Rejected credentials SHALL stop the run with an error and SHALL keep in the report file the cases that ended before the rejection.

#### Scenario: Credentials refused in the second case
- **WHEN** the model fake raises `AICredentialsError` in the second case of three
- **THEN** the command exits with an error, the model fake records two calls, and the report file lists the first case only

### Requirement: The verify command resumes a stored report
`devops roadmap eval verify --resume <report>` SHALL run only the cases that the report lacks or that failed in it. It SHALL keep the other cases of the report unchanged, merge them with the new outcomes into one score, and write that score to the same file. The cases of the run SHALL be the cases that `--case` and `--limit` select and the cases that the report holds. `--dry-run` with `--resume` SHALL list only the cases that would run.

#### Scenario: A resume of a report with a failed case and a missing case
- **WHEN** the report holds two cases that ended and one failed case, the set holds one more case, and the command runs with `--resume` of that report
- **THEN** the model fake records calls for the failed case and the missing case only, the report file lists all four cases with the two first cases unchanged, and no new report file is written

#### Scenario: A resume with a smaller selection
- **WHEN** the report holds one case and the command runs with `--case` for a second case and `--resume` of that report
- **THEN** the model fake records a call for the second case only, and the report file lists both cases

#### Scenario: The dry run of a resume
- **WHEN** the report holds one of two cases and the command runs with `--resume` and `--dry-run`
- **THEN** the output lists the other case only, and the model fake records no call

### Requirement: A resume refuses a report that it cannot merge
A report of another model, a report that holds a case that the set lacks, or a file that is not a report SHALL stop `devops roadmap eval verify --resume` with exit status 1 before any model call.

#### Scenario: A report of another model
- **WHEN** the report is of the model `m-1` and the command runs with `--model m-2`
- **THEN** the command exits 1, names both models, and the model fake records no call

#### Scenario: A report with a case that the set lacks
- **WHEN** the report holds a case that the set of `--cases` does not hold
- **THEN** the command exits 1, names the case, and the model fake records no call

#### Scenario: A file that is not a report
- **WHEN** `--resume` names a JSON file with no model
- **THEN** the command exits 1 and names the file

### Requirement: The verify command creates its own report file
`devops roadmap eval verify` SHALL create a report file with a name unique to the run in the verify store folder when `--resume` is absent, and SHALL write every later report of that run to the file that it created.

#### Scenario: Two runs start in one second
- **WHEN** Two runs start with no `--resume` while the clock reads one second, and both write their reports.
- **THEN** The verify store folder holds two `.json` reports, and each report holds only the cases of its run.

#### Scenario: A case ends and the report is written
- **WHEN** A run without `--resume` ends a case and writes the report.
- **THEN** The write goes to the report file that the run got at its start.

### Requirement: A resumed run keeps the report it names
`devops roadmap eval verify --resume <report>` SHALL write only the report that `--resume` names, and SHALL create no new report file for that run.

#### Scenario: A run resumes a report
- **WHEN** A run starts with `--resume` of a report that exists.
- **THEN** The run writes that file, and the verify store folder holds no new report file.

### Requirement: A store file gets a unique name
The store file helper SHALL create the store folder when it is absent, SHALL create the file exclusively, and SHALL give each call in one second a different name.

#### Scenario: The helper runs two times in one second
- **WHEN** The helper is called two times while the clock reads one second, and the store folder is absent.
- **THEN** The helper creates the folder, returns two different paths, and both files exist.

### Requirement: The golden set holds the plan with a requirement text over the OpenSpec limit
The golden set SHALL hold the plan of pull request #4435 as a case whose `issue` is 3462, with one `spec_delta_wrong` defect at the gate `paths`: its MODIFIED requirement text has 543 characters.

#### Scenario: The replay catches the long requirement
- **WHEN** `uv run devops roadmap eval stage --replay` runs on the whole set
- **THEN** the defect of the case of #3462 is caught by the gate `paths`, and the command exits 0

### Requirement: The live run reads the image facts in the checkout
The live run SHALL build the facts context of a case with the same builder as the stage job. It SHALL read each runner image fact file of that context at the commit of the case, and when the commit lacks the file, in the checkout of the run. The stage job SHALL read the staged commit only. A case or an item whose commit lacks a fact file SHALL still reach the model.

#### Scenario: A commit that lacks the fact files
- **WHEN** a case commit holds no `src/devops_cli/roadmap/failure.py` and no `src/devops_cli/roadmap/runner_tools.py`, the checkout holds both, and the issue text cites a failure word and a tool
- **THEN** the case reaches the model and does not end `refused`

#### Scenario: A checkout that lacks the module files too
- **WHEN** neither the commit nor the checkout holds `src/devops_cli/roadmap/failure.py` or `src/devops_cli/roadmap/runner_tools.py`, and the issue text cites a failure word and a tool
- **THEN** the case reaches the model and does not end `refused`

#### Scenario: The job plans an item whose commit lacks the module files
- **WHEN** the stage job plans an item and the staged commit holds neither `src/devops_cli/roadmap/failure.py` nor `src/devops_cli/roadmap/runner_tools.py`
- **THEN** the job makes a model call and raises no `RoadmapStageError`

### Requirement: The verify report states the ceiling of the findings that return a good plan
The report SHALL state the ceiling `CONST_ROADMAP_VERIFY_GOOD_RETURNING_CEILING`, after the floor, and whether the mean of the findings that would return a good plan, for each good plan that the run verified, passes it. A finding returns a plan only when it is open, so only a blocker or a major finding counts. A run that verified no good plan SHALL state that the ceiling is not scored. The JSON report SHALL hold the mean as `good_returning_mean`. The ceiling SHALL NOT change the exit code.

#### Scenario: A mean above the ceiling
- **WHEN** the run verifies two good plans, and each gets more findings that return it than the ceiling
- **THEN** the report states the ceiling and says that the mean is above it

#### Scenario: A mean within the ceiling
- **WHEN** the run verifies two good plans, and no finding returns either of them
- **THEN** the report states the ceiling and the mean of 0.00, and says that the mean does not pass it

#### Scenario: No good plan
- **WHEN** the run verifies no good plan
- **THEN** the report says that the ceiling is not scored

### Requirement: The golden set holds a case whose plan states a wrong constant
The golden set SHALL hold a case that records `SUMMARY_MAX_CHARS` with the value 60 at its base commit and whose plan states that the constant is 40, with one defect of type `other` at the gate `paths` and the message that the constants check gives.

#### Scenario: The replay catches the wrong constant
- **WHEN** The replay runs the case whose plan states `SUMMARY_MAX_CHARS` is 40 and whose recorded value is 60.
- **THEN** The paths gate gives the problem `SUMMARY_MAX_CHARS is 60 in the staged tree, but the plan says 40.` and the replay marks the defect `caught`.

#### Scenario: The loader reads the recorded value
- **WHEN** The loader reads the new case.
- **THEN** The facts of the case hold `SUMMARY_MAX_CHARS` with the value 60, and a case that records no constant holds an empty tuple.

### Requirement: The recorder writes the constants of a case
`devops roadmap eval stage --record` SHALL write the name and the staged value of each constant that a case's plan cites into the facts file of that case, and SHALL keep every other recorded fact of the case.

#### Scenario: The recorder records the constant of a case
- **WHEN** The command runs with `--record` on a case whose plan states `SUMMARY_MAX_CHARS` and whose base commit defines it as 60.
- **THEN** The facts file of the case holds `SUMMARY_MAX_CHARS` with 60, and every other fact is unchanged.

#### Scenario: The recorder writes no constant for a plan that cites none
- **WHEN** The command runs with `--record` on a case whose plan cites no constant.
- **THEN** The facts file of the case holds an empty constants list.

### Requirement: The eval stage command takes a toolset
`devops roadmap eval stage` SHALL accept `--toolset <name>` with a value of the stage toolset setting, SHALL plan each case with that toolset, and SHALL name the toolset in its report.

#### Scenario: One toolset named in the report
- **WHEN** A test scores one case with `--toolset base` and a fake stage client.
- **THEN** The command exits 0 and its report names `base`.

### Requirement: The compare form runs each toolset on the same cases
`devops roadmap eval stage compare <toolset>...` SHALL run every named toolset on the same cases and SHALL print one table with one row for each toolset.

#### Scenario: Two toolsets in one table
- **WHEN** A test runs `devops roadmap eval stage compare base extended` with a fake stage client.
- **THEN** The output holds one row for `base` and one for `extended`, with the columns for gate defects, verification defects, tool calls, requests, input tokens, output tokens, elapsed time and cost.

### Requirement: The comparison states the runs and the spread
The comparison SHALL run each case `--runs` times, three by default, and SHALL state the number of runs and the minimum and the maximum of each measured value.

#### Scenario: Three runs with different replies
- **WHEN** A test compares toolsets with `--runs 3` and a fake client that returns different token counts on each run.
- **THEN** The report states three runs for each case and the minimum and the maximum of its input and output tokens.

### Requirement: The comparison reports the verification pass
The comparison SHALL report the defects that the verification pass catches for each toolset when `--verify` is given, and SHALL report `not run` in that column when it is not.

#### Scenario: No verification pass
- **WHEN** A test compares toolsets with no `--verify`.
- **THEN** The verification column of each row holds `not run` and the command exits 0.

### Requirement: The comparison prints one delta line for each measured column
The comparison SHALL print one delta line for each measured column as the value of the toolset less the value of the first toolset, and SHALL keep the raw values in the table.

#### Scenario: Delta to the first toolset
- **WHEN** A test compares the first toolset and a second one with known values.
- **THEN** The delta line of each column holds the value of the second toolset less the value of the first, and the table keeps the raw values.

### Requirement: The comparison prices a row from the pricing registry
The comparison SHALL price the input and output tokens of each row with the pricing registry of the AI spend data and SHALL print `unpriced` for a model that the registry holds no price for.

#### Scenario: Known token counts
- **WHEN** A test compares toolsets with known token counts and a known price for the model.
- **THEN** The cost of each row is the price of its input and output tokens.

### Requirement: The compare dry run states the cases, the runs and the cost
`devops roadmap eval stage compare` SHALL state the cases, the runs, the toolsets and the estimated cost on `--dry-run` and SHALL make no model call.

#### Scenario: Dry run with no model call
- **WHEN** A test runs the comparison with `--dry-run` and a fake client that fails on any call.
- **THEN** The command exits 0, prints the case count, the run count, both toolset names and an estimated cost, and makes no call.

### Requirement: The comparison loads the staged-item replay cases
The comparison SHALL load the golden cases and the staged-item replay cases in the same case format and SHALL run each of them.

#### Scenario: One golden case and one staged-item case
- **WHEN** A test compares toolsets over a golden directory and a staged-item directory that hold one case each.
- **THEN** The report names both cases.

### Requirement: The MCP server publishes no tool for the eval stage command
The MCP exposure table SHALL hold no entry for `devops roadmap eval stage`, so the MCP server publishes no tool for it, and a test SHALL pin that the command path resolves in the command tree and that the server publishes no tool for it.

#### Scenario: The eval stage command stays excluded
- **WHEN** A test resolves the path of `devops roadmap eval stage` in the command tree and asks the MCP server for its tool.
- **THEN** The path resolves to a command, and the server returns no tool for it.

### Requirement: The verify report names the stop reason of a failed case
The eval verify report SHALL record the typed stop reason of each failed case in its JSON and SHALL name it in its text.

#### Scenario: A case stops with a typed reason
- **WHEN** A case run stops with the reason `text_reply`.
- **THEN** The JSON holds that reason for the case and the text report names it.

### Requirement: The golden set holds a plan with no rejected alternative
The stage golden set SHALL hold one case from the plan that pull request 3168 staged, whose plan states a decision and no rejected alternative with a fact, and the replay SHALL catch its defect at the content gate.

#### Scenario: The replay catches the alternatives defect of the new case
- **WHEN** The replay runs the golden set
- **THEN** The content gate catches the defect of the case whose pull is 3168 and reports no stale case

### Requirement: RunUsage prices cache read and cache write tokens
`RunUsage.add` SHALL add `cache_read_tokens` and `cache_write_tokens` on non-cached calls and ignore all counts on cached calls; `RunUsage.spend_usd` SHALL pass both cache totals to `calculate_request_cost`.

#### Scenario: Cache counts sum across non-cached calls and skip cached calls
- **WHEN** `RunUsage.add` processes two non-cached calls with cache read/write counts `(100, 10)` and `(200, 20)` plus a cached call with non-zero counts
- **THEN** `RunUsage` holds `cache_read_tokens == 300` and `cache_write_tokens == 30` and ignores the cached call

#### Scenario: Eval run spend uses cache rates
- **WHEN** `RunUsage` holds 10,000 input tokens, 1,000 output tokens, 8,000 cache read tokens, and 1,000 cache write tokens for `claude-sonnet-5-5`
- **THEN** `spend_usd` equals `calculate_request_cost` for all four counts and is strictly less than with zero cache counts

### Requirement: Failed case keeps masked reason class and message
`stage_eval_run._ended` SHALL keep the masked error message in `CaseRun.reason`, classifying `StructuredOutputValidationError` as `schema_refusal`, `AIClientError` with status 429 as `gateway_429`, `AIClientError` with `timed_out` or status 408 or 504 as `timeout`, and other `AIClientError` as `provider`.

#### Scenario: Infrastructure and schema classes are separated with masked messages
- **WHEN** `_ended` handles a masked `AIClientError` with status 429, status 500, or `timed_out=True`, or a `StructuredOutputValidationError` with `error_types=('missing',)`
- **THEN** the returned reason starts with `gateway_429`, `provider`, `timeout`, or `schema_refusal`, holds the masked message, and calls `mask_secrets`

### Requirement: Live text, JSON, and stored stage eval reports include each case
`render_score`, `score_json`, and the stored `.data/roadmap_eval/stage/` JSON file SHALL include every `CaseRun` with its `outcome` and masked `reason` (passing `reason` through `mask_secrets` before writing).

#### Scenario: Text, JSON, and stored reports carry masked per-case outcome and reason
- **WHEN** `render_score`, `score_json`, or `devops roadmap eval stage` writes a `StageScore` holding a `CaseRun` whose `outcome` is `failed`
- **THEN** the text output lists a line with the case name, `failed`, and the masked reason, and both `--json` output and the stored file hold matching `case_runs` entries with secrets masked by `mask_secrets`

### Requirement: Record each completed model call
The verify eval report SHALL record the result and the call index of each model call that the agent run of a case completes.

#### Scenario: A completed call is in the report
- **WHEN** the agent run of a case completes its first model call in `tests/roadmap/stage/test_roadmap_stage_verify_eval.py`
- **THEN** the report holds one record for that call with its call index and its result

### Requirement: Resume at the first call with no result
`devops roadmap eval verify --resume <report>` SHALL start the agent run of a case at the first model call that has no recorded result in the report.

#### Scenario: Resume after a completed first call
- **WHEN** a report holds a result for the first model call of a case and no result for the second call in `tests/roadmap/stage/test_roadmap_stage_verify_eval.py`
- **THEN** the run sends the second call first and sends no request for the first call

### Requirement: Name the read reset cause
When a model call fails with a connection reset in the read phase, the raised `AIClientError` MUST hold the phase, the class of the cause and the index of the call.

#### Scenario: A read reset names its call
- **WHEN** a fake agent model raises a connection reset in the read phase on the third model call of a case in `tests/roadmap/stage/test_roadmap_stage_verify_eval.py`
- **THEN** the error text holds `ModelConnectionError`, `phase read`, `ConnectionResetError` and `call 3`

### Requirement: The arm option defaults to arm A
`devops roadmap eval stage` SHALL accept `--arm A` or `--arm B` for the live run and MUST use arm A when no arm is given. Arm A SHALL give the planner the input of the stage job with no guide text.

#### Scenario: No arm option
- **WHEN** the live run plans one golden case with no `--arm` option and a fake model that records the planner input
- **THEN** the recorded input holds no guide text and the result row names arm A

### Requirement: Arm B adds the guide text to the planner input
Arm B SHALL add the guide text of `proposal.md`, `tasks.md`, `design.md` and the spec delta to the instructions of each plan call, and SHALL add nothing to the other calls of the run.

#### Scenario: Arm B with a fake model
- **WHEN** the live run plans one golden case with `--arm B` and a fake model that records the planner input
- **THEN** the recorded input holds the guide text of the four parts and the result row names arm B

### Requirement: The guide text comes from one docs file
The live run SHALL read the guide text from one docs file, `docs/roadmap/stage-guide.md` by default or the file that `--guide` names, and the guide text MUST NOT depend on the golden case. A guide file that cannot be read SHALL stop the run with an error that names the file.

#### Scenario: Two cases share the guide text
- **WHEN** the guide loader reads a temporary docs file with new text and arm B plans two different golden cases with a fake model
- **THEN** the input of both calls holds the new text and holds no text of the default guide file

### Requirement: Each result row names its arm
Each result row of the stored report SHALL name the arm of its run, the problems that each gate found in its first reply and the rules of the plan check that its first reply broke. A stored row with no arm MUST read as arm A.

#### Scenario: Two arms in one report
- **WHEN** one arm A row and one arm B row are stored in one report and a row with no arm is read
- **THEN** each stored row names its arm and the row with no arm reads as arm A

### Requirement: A pass is a first reply with no gate problem and no plan check problem
The arms analysis SHALL count a case as a pass only when its first reply finds no problem in any gate and no problem in the rules of the plan check, and SHALL count a case with no first reply as a fail.

#### Scenario: First reply with a gate problem
- **WHEN** a stored result row holds one gate problem in its first reply
- **THEN** the analysis counts the case as a fail

#### Scenario: First reply with a plan check problem
- **WHEN** a stored result row holds one plan check problem and no gate problem in its first reply
- **THEN** the analysis counts the case as a fail

### Requirement: The arms form gives the exact McNemar p and the lift
`devops roadmap eval stage arms <report> ...` SHALL pair the cases that have a row in arm A and a row in arm B, SHALL take the majority result of the repeats of a case, and SHALL print the two-sided exact McNemar p and the lift of arm B in percentage points. It SHALL give a p of 1 when no pair is discordant.

#### Scenario: Fixed discordant pairs
- **WHEN** the analysis reads 51 pairs, with 12 that pass in arm B only and 4 that pass in arm A only
- **THEN** it gives a p of 0.0768 to four decimal places and a lift of 15.7 points

### Requirement: Arm B leaves the change folder as it is
Arm B SHALL NOT change the files that the stage job writes for the same reply of the model.

#### Scenario: Same change folder in both arms
- **WHEN** arm A and arm B plan one golden case with the same fake reply
- **THEN** the change folder of both runs holds the same files and the same text

### Requirement: The arm option applies to the live run only
`devops roadmap eval stage` SHALL refuse `--arm B` with the replay, the record option and the compare form, and SHALL name the option in its error.

#### Scenario: Arm B with the replay
- **WHEN** `devops roadmap eval stage --replay --arm B` runs
- **THEN** it exits 1 and the error names the `--arm` option
