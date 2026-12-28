# roadmap-explain Specification

## Purpose
How `devops roadmap explain` tells a person or an agent, for one roadmap issue, whether the stage job and the implement job take it, and the first rule that stops each job when they do not.

## Requirements

### Requirement: The command names the first rule that stops each job
`devops roadmap explain <issue>` SHALL print, for the refine job, the stage job and the implement job, `yes` or `no`. For `no` it SHALL print the reason of the first rule that fails. The rules and their order SHALL be those of the job. The reasons SHALL be the texts of the "Left out" list that `implement --plan` and the report of a stage Job print, and, for refine, the wait of the item. The rules are not an item or closed, the filter, the rules of the job, then the limit of a run.

#### Scenario: An item of medium effort
- **WHEN** a Planned item holds `effort/medium` and the implement filter asks for `effort/low`
- **THEN** the implement job is `no` and the reason names the family `effort`, the value `low` that the filter takes, and the value `medium` that the item has

#### Scenario: A claimed item
- **WHEN** a Ready item that the filter names holds `owner/human`
- **THEN** the stage job and the implement job are `no`, and the reason is "It is claimed by human."

#### Scenario: A stopped item
- **WHEN** a Staged item holds `implement.stopped` and no retry comment follows
- **THEN** the implement job is `no` and the reason is the text of the stop

#### Scenario: An unplanned item
- **WHEN** a Ready item of low effort has no staged branch and no change folder on the default branch
- **THEN** the implement job is `no` and the reason says that it is neither Staged nor Planned, and the stage job is `yes`

#### Scenario: A recorded group over the budget
- **WHEN** the record of a Ready item holds `stage.needs_split` made with the file cap of now
- **THEN** the stage job is `no` and the reason is the text of the recorded split

#### Scenario: Not an item or closed
- **WHEN** the issue is closed, has no priority label, or does not exist
- **THEN** the three jobs are `no` and the reason says that it is closed or that it is no item

#### Scenario: The limit of a run
- **WHEN** an item passes every rule and the limit of a run is filled by items of higher priority
- **THEN** the job is `no` and the reason names the limit

#### Scenario: An item the job takes
- **WHEN** an item passes every rule within the limit
- **THEN** the job is `yes`

#### Scenario: An item that waits on a person in refine
- **WHEN** a New item's last refine round left a question for a person and no reply, closed issue or changed file follows
- **THEN** the refine job is `no` and the reason says that the item waits on a person and what makes refine look again

#### Scenario: An item the stage job returned twice
- **WHEN** a New item has `refine.returned_body_hash` equal to its `refine.body_hash` and a stage comment follows refine's last comment
- **THEN** the refine job is `no` and the reason says that the stage job returned the item twice on the same body

#### Scenario: A New item with no round
- **WHEN** a New item has no refine record
- **THEN** the refine job is `yes`

#### Scenario: A refine section that refine has not read
- **WHEN** an open New item holds a refine section that does not hash as `refine.section_hash`, and no other wait applies
- **THEN** the refine job is `yes` and the output names no wait for a body edit

### Requirement: The dry run lists the reads
`explain --dry-run` SHALL make no request and SHALL list the reads of a run. Its dry-run class SHALL be `request-plan`.

#### Scenario: A dry run
- **WHEN** `explain 7 --dry-run` runs with processes and sockets refused
- **THEN** the exit status is 0, the output says that no request was made and lists the read of issue 7, and it lists no write

### Requirement: The options replace the filter and the limit for one run
`--filter family=value` SHALL replace the filter of both jobs and `--limit` SHALL replace the limit of both jobs. With neither, `explain` SHALL use the filter settings of the process that runs it, and the limit that the Service uses for each job.

#### Scenario: A filter option
- **WHEN** `explain 7 --filter effort=medium` runs for an item with `effort/medium`
- **THEN** the filter reason does not appear for either job

### Requirement: The command names the limit on Planned items
For the stage job, `devops roadmap explain <issue>` SHALL print `no` for an item that the limit `roadmap.stage.planned_limit` holds, and the reason SHALL name the setting, the count of open Planned items and the priorities that pass the limit. It SHALL print `yes` for an item with the priority `P1-High` that passes every other rule. When no `--limit` or other option names it, the limit SHALL be the setting that the Service uses.

#### Scenario: An item that the limit holds
- **WHEN** 2 items are Planned, the setting is 2, and a Ready `P2-Medium` item passes every other rule
- **THEN** the stage job is `no`, and the reason names `roadmap.stage.planned_limit`, the count 2, and `P0-Critical or P1-High`

#### Scenario: A P1 item at the limit
- **WHEN** 1 item is Planned, the setting is 1, and a Ready `P1-High` item passes every other rule
- **THEN** the stage job is `yes`

#### Scenario: An item under the limit
- **WHEN** 2 items are Planned, the setting is 3, and a Ready `P2-Medium` item passes every other rule
- **THEN** the stage job is `yes`

#### Scenario: The limit from the settings
- **WHEN** the variable `DEVOPS_CLI_ROADMAP_STAGE_PLANNED_LIMIT` holds 1, 1 item is Planned, and a Ready `P2-Medium` item passes every other rule
- **THEN** the stage job is `no` with the reason of the limit

### Requirement: The command reports an item that the stage job holds for a retry
For the stage job, `devops roadmap explain <issue>` SHALL read `stage.failed_at`, `stage.failed_error` and `stage.failed_class` in the job record of the item on GitHub. When the failure is younger than the wait of its class (`RETRY_AFTER`, and `ci_infra` for a record with no class), the stage job SHALL be `no`, and the reason SHALL name the error class and the time after which the job takes the item again.

#### Scenario: A held item
- **WHEN** the job record of a Ready item holds a failure of 5 minutes ago with the error `RoadmapStageError` and the class `plan_defect`
- **THEN** the stage job is `no` and the reason names `RoadmapStageError` and the time 1 hour after the failure

#### Scenario: A held item with no class
- **WHEN** the job record of a Ready item holds a failure of 5 minutes ago with the error `AIClientError` and no class
- **THEN** the stage job is `no` and the reason names `AIClientError` and the time 1 hour after the failure

### Requirement: The implement verdict names the effort set and the fallback pass
`devops roadmap explain` SHALL name, on a line under the implement job, the effort set of the job and whether the fallback pass applies to the item. The fallback pass SHALL apply to an item only when the item's effort is the effort of the pass in use and that pass is not the first value of the set. When the filter names `effort`, the line SHALL say that the set does not apply.

#### Scenario: A medium-effort item uses the fallback
- **WHEN** the user runs `devops roadmap explain <number>` on a Ready medium-effort item while no low-effort item is selectable
- **THEN** the output names the effort set `low,medium` and says that the fallback pass applies to the item

#### Scenario: A medium-effort item waits for a low-effort item
- **WHEN** the user runs `devops roadmap explain <number>` on a Ready medium-effort item while a Ready low-effort item is selectable
- **THEN** the implement job is `no`, the reason names the effort `low` that the run takes first, and the output says that the fallback pass does not apply to the item

#### Scenario: A high-effort item is outside the set
- **WHEN** the user runs `devops roadmap explain <number>` on a Ready high-effort item
- **THEN** the implement job is `no` and the reason names the family `effort`, the values `low or medium`, and the value `high`

### Requirement: Explain names the plan pull request of a rejected item
`devops roadmap explain <issue>` SHALL print, for the stage job, the reason that the job gives for an item that holds a `stage.rejected` record, and the reason SHALL name the plan pull request that a person closed.

#### Scenario: A rejected item that is Ready again
- **WHEN** a Ready item holds a `stage.rejected` record for pull request 7, its text hashes as recorded and no named file changed
- **THEN** the stage job is `no` and the reason names pull request 7 and says what ends the leave-out

### Requirement: Explain names a refine job failure
For a New item whose last refine round recorded the next step `failed`, `explain` SHALL say that the refine job failed, with the failed check names, and that a body edit makes refine try again. For the next step `retry`, `explain` SHALL say that the job failed and that the next round tries again.

#### Scenario: A job failure at the limit
- **WHEN** a New item records `refine.next_step` as `failed` and `refine.failed_check` as `problem_statement`
- **THEN** the refine job is `no` and the reason names `problem_statement` and a body edit

#### Scenario: A retry
- **WHEN** a New item records `refine.next_step` as `retry`
- **THEN** the refine job is `yes`

### Requirement: The JSON object gives the same totals
The command SHALL give the same totals as a JSON object when it runs with `--json`.

#### Scenario: The JSON object agrees with the text
- **WHEN** the command runs with `--json` on the fixture item
- **THEN** the JSON object holds `tokens_total` 1500, `seconds_total` 90, `repair_rounds` 1 and `outcomes` with 1 failed and 1 passed, and the text output holds the same values

### Requirement: Explain names a refine failure wait
For a New item whose job record holds `refine.failed_at` younger than the wait of `refine.failed_class` and the Priority of the item, `devops roadmap explain <issue>` SHALL print that the refine job is `no`, and the reason SHALL name the time after which refine takes the item again.

#### Scenario: A held item
- **WHEN** a New P2 item's refine round failed with a `provider` error at 12:00 UTC and the clock reads 12:10
- **THEN** the refine job is `no` and the reason names 13:00

#### Scenario: A held P1 item
- **WHEN** a New P1 item's refine round failed with a `provider` error at 12:00 UTC and the clock reads 12:03
- **THEN** the refine job is `no` and the reason names 12:05

#### Scenario: A P1 item after the short wait
- **WHEN** a New P1 item's refine round failed with a `provider` error at 12:00 UTC and the clock reads 12:10
- **THEN** explain does not say that the wait holds the item

### Requirement: Explain prints item phase and phase age
`devops roadmap explain <issue>` SHALL print the phase and the phase age of the issue. For an item whose record holds `implement.result` equal to `drafted`, it SHALL read the pull request of `implement.pr`, one read, and the phase SHALL be `in-review` while that pull request is a draft and `ready-for-review` when it is out of draft.

#### Scenario: Explain prints the phase and phase age of an item
- **WHEN** `devops roadmap explain 7` runs on an open item
- **THEN** the output includes the phase of the item and its phase age

#### Scenario: A drafted delivery out of draft
- **WHEN** the item records `implement.result` equal to `drafted` and `implement.pr` 77, and pull request 77 is open and out of draft
- **THEN** the phase is `ready-for-review`

### Requirement: Explain names the follow command of the item
The explain command SHALL print the follow command with the number of the item, and MUST send no request for it.

#### Scenario: The output of an item
- **WHEN** A test renders the explanation of one item.
- **THEN** The output holds the follow command followed by the number of the item.

### Requirement: Explain names the step, the class, the attempts and the action left of a stopped item
When the job record of the item holds `implement.stopped`, `devops roadmap explain` SHALL print the step that stopped it, the class of the failure and the action left, from the record alone.

#### Scenario: A stopped item with a class and an action left
- **WHEN** the record holds `implement.stopped`, `implement.failure` with `types` and `implement.left_action` with `wait`
- **THEN** the report names `types` and `wait`

#### Scenario: A stop with no class and no action left on record
- **WHEN** the record holds `implement.stopped` and neither `implement.failure` nor `implement.left_action`
- **THEN** the report states that the record holds no class and no action left, and it still prints the line of the stop

### Requirement: Explain lists open sub-issues and related open issues for a tracker
When `explain_item` inspects an open tracker (`item.is_tracker`), it SHALL preserve the refine (`refine_left_tracker`) and stage (`stage_left_tracker`) job verdicts while populating the tracker's open sub-issues (with status and open blocker numbers) and open related issue references from person-written body text. `render_explanation` SHALL print these open sub-issues and related open issues for a tracker without changing the output of non-tracker items.

#### Scenario: Explain prints open sub-issues, blocker state, and related issues of a tracker
- **WHEN** `devops roadmap explain` runs on a tracker that has ready unblocked sub-issue `#12`, blocked sub-issue `#13` (waiting on `#12`), and open related issue `#15` in its body
- **THEN** the refine verdict remains `refine_left_tracker`, and the rendered report names open sub-issues `#12` (unblocked) and `#13` (blocked by `#12`) as well as related open issue `#15`

#### Scenario: Explain prints guidance when a tracker has no open sub-issues
- **WHEN** `devops roadmap explain` runs on an open `type/epic` tracker whose open sub-issues and related open issues are empty
- **THEN** the rendered report states that no open sub-issues were found and advises closing if delivered or filing sub-issues

### Requirement: Explain names the edited body
`devops roadmap explain` SHALL report the body edit as the reason that refine is due when an open `Ready` item was edited outside its refine section after its last refine round.

#### Scenario: Explain an edited Ready item
- **WHEN** `explain_item` and `render_explanation` run on an open `Ready` item whose text outside the refine section differs from `refine.body_hash`
- **THEN** the rendered Refine line names the edit of the body

### Requirement: Explain names the new comment
`devops roadmap explain` SHALL report the new trusted comment as the reason that refine is due when an open `Ready` item has a trusted person comment after its last refine round.

#### Scenario: Explain a Ready item with a new comment
- **WHEN** `explain_item` and `render_explanation` run on an open `Ready` item with a trusted comment after its last refine round
- **THEN** the rendered Refine line names the new comment

### Requirement: Explain names the open onboarding issue for missing dependencies
When `explain_item` evaluates an item left out by `stage` due to missing `openspec/config.yaml`, `Explanation` and `render_explanation` SHALL name the repository's open onboarding issue: the open issue whose body starts, after the leading whitespace, with `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`, the text `<!-- devops roadmap onboard -->`. The finder SHALL apply the start-of-body test that the roadmap listing applies, and SHALL name no issue whose body holds the marker after other text.

#### Scenario: Stage holds an item while an open onboarding issue exists
- **WHEN** `explain_item` and `render_explanation` run on a fake store where `openspec/config.yaml` is missing and an open issue carries `CONST_ROADMAP_ONBOARD_ISSUE_MARKER` at the start of its body
- **THEN** `Explanation.onboarding_issue` equals that issue number and the rendered explanation includes `#{number}`.

#### Scenario: The only issue that holds the marker quotes it
- **WHEN** `explain_item` and `render_explanation` run on a fake store where `openspec/config.yaml` is missing and the only open issue holds `CONST_ROADMAP_ONBOARD_ISSUE_MARKER` after other text
- **THEN** `Explanation.onboarding_issue` is `None` and the rendered explanation names no onboarding issue

### Requirement: The explain command reads and writes nothing
The command SHALL call no model, SHALL write nothing to GitHub or to git, and SHALL change no label, comment or record. It SHALL read the issues, the branches and the change folders that the plan of the job reads.

#### Scenario: A read-only run
- **WHEN** `explain` runs with a model client that fails the test when it is built and a store that records writes
- **THEN** the exit status is 0 and the store records no write

### Requirement: Roadmap store opener uses the intake listing snapshot
`roadmap_shared._open_store` SHALL pass `listing=intake_listing()` to `get_roadmap_store` so CLI commands including `devops roadmap explain` reuse saved snapshots and fetch only the open issues and the issues changed since the snapshot watermark on subsequent runs.

#### Scenario: Explain opens the store with the intake listing
- **WHEN** `explain_cmd` opens the store through `_open_store`
- **THEN** `get_roadmap_store` receives `listing=intake_listing()`

#### Scenario: Second run reads only issues updated since the watermark
- **WHEN** `_open_store` runs twice for a repository with a saved snapshot
- **THEN** the second run requests only the open issues and the issues updated at or after the watermark

### Requirement: Explain names the reason that an issue is no item

`devops roadmap explain <issue>` SHALL give the first reason that the issue is no item, in this order: the issue does not exist or is a pull request; its author is in `roadmap.skip_authors`; it is the onboarding issue; it has no Priority label. The heading SHALL hold the issue title when the issue exists.

#### Scenario: An onboarding issue with a Priority label

- **WHEN** a test in `tests/roadmap/test_roadmap_explain.py` explains an open issue with a Priority label whose body starts with `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`
- **THEN** each job verdict gives the onboarding reason, the explanation title holds the issue title, and `uv run pytest tests/roadmap/test_roadmap_explain.py -q` passes

#### Scenario: An issue of a skipped author

- **WHEN** a test in the same file explains an open issue with a Priority label whose author is in `roadmap.skip_authors`
- **THEN** each job verdict gives the skipped-author reason, and `uv run pytest tests/roadmap/test_roadmap_explain.py -q` passes

#### Scenario: The onboarding reason names the close rule

- **WHEN** the explanation gives the onboarding reason
- **THEN** the text says that the issue is the onboarding status record of the Service and that the onboard row closes it when no row needs an action and no person step or agent step is open

### Requirement: Explain names the hold of the implement lane
For an open item, the command SHALL print one line with the start time and the cause of the hold when the implement lane of the repository is held. It SHALL print no such line when the lane is not held, or when `roadmap.state.url` names no store. The hold SHALL NOT change the verdict of a job.

#### Scenario: A held lane
- **WHEN** the implement lane of the repository is held since 2026-12-14T02:00:00Z and `explain` runs on an open item
- **THEN** the report holds the line `Implement lane of the repository: held since 2026-12-14T02:00:00Z, cause job_start_failed.`, and the verdict of the implement job is the verdict of a lane that is not held

#### Scenario: A lane that is not held
- **WHEN** the implement lane of the repository is not held
- **THEN** the report holds no line of a hold

### Requirement: Explain names the entries and the origin of each filter
`devops roadmap explain <issue>` SHALL print one line with the entries of the stage filter, the entries of the implement filter and the origin of the filter: `process settings` with no `--filter` option, else `--filter`. An entry SHALL read `family=value`, in the order of the families with the values of one family sorted; an empty filter SHALL read `none`.

#### Scenario: The filter of the process settings
- **WHEN** `explain_item` runs for an open item with no `--filter` option, with `roadmap.stage.filter` equal to `status=ready` and `roadmap.implement.filter` equal to `status=ready`, `status=planned`
- **THEN** the report holds the line `Filters (process settings): stage status=ready; implement status=planned, status=ready.`

#### Scenario: The filter of the command-line option
- **WHEN** `devops roadmap explain 5332 --filter status=ready --filter type=bug` runs for a Ready item with the labels `type/chore` and `status/ready`
- **THEN** the report holds the line `Filters (--filter): stage status=ready, type=bug; implement status=ready, type=bug.`, and the stage line reads `Stage job: no. The filter takes type bug. The item has type chore.`

#### Scenario: An item that is no item of the roadmap
- **WHEN** `devops roadmap explain <issue> --filter status=ready` runs for a closed issue or for a number that is no item
- **THEN** the report holds the line `Filters (--filter): stage status=ready; implement status=ready.` and the three jobs are `no`

### Requirement: The filter line holds the implement entries before the effort set
The implement entries of the `Filters` line SHALL be the entries of the filter that the implement job received, before the effort set of the job applies.

#### Scenario: An implement filter with no effort entry
- **WHEN** `devops roadmap explain` runs with `roadmap.implement.filter` equal to `status=ready`, `status=planned` and `roadmap.implement.effort` equal to `low`, `medium`
- **THEN** the implement entries of the line are `status=planned, status=ready` and name no effort entry, and the effort line names `low,medium`

### Requirement: The report line keeps the order of the other lines
The `Filters` line SHALL sit in the header block of the report, before the job verdicts, and SHALL NOT move the effort line or the follow line.

#### Scenario: The effort line stays second to last
- **WHEN** `render_explanation` renders an explanation of an item whose stage filter and implement filter are not empty
- **THEN** the `Filters` line is above the blank line and the job lines, and the effort line is the second-to-last line of the report

### Requirement: The workflow document and the help name the origin of the filter
`docs/ROADMAP_WORKFLOW.md` SHALL state that `devops roadmap explain` uses the filter settings of the process that runs it, and SHALL name `--filter` for the check of an Item against the filter of the Service. `HELP.roadmap.explain` SHALL name the `Filters` line and `--filter`, and SHALL NOT say that the command uses the filter of the Service.

#### Scenario: The workflow document and the command help are valid
- **WHEN** `docs/ROADMAP_WORKFLOW.md` and the help text of `devops roadmap explain` are updated in the pull request
- **THEN** `uv run pre-commit run rumdl-check --all-files` and `uv run devops docs check` pass, the document states that `explain` uses the filter settings of its process and names `--filter` for the filter of the Service, and `docs/CLI_REFERENCE.md` holds the same statement from the help text
