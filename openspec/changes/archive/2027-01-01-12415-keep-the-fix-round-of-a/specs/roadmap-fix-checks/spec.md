# Spec Delta

## ADDED Requirements

### Requirement: A fix round of a plan draft gets a task that keeps to the plan
When the pull request holds only a plan (`DraftKind.STAGE_PLAN`), the task of the fix-checks agent
SHALL state that the pull request holds only a plan, that the agent changes only the files of the
change folder, and that it implements nothing, ticks no task and archives nothing. The task SHALL
carry the log of the failed check or the text of the reviews as data, as the other two tasks do.

#### Scenario: The task of a plan draft
- **WHEN** the round prepares the inputs of a pull request that the item's `stage.pr` names, with the title of a plan draft
- **THEN** the task of the agent states that the pull request holds only a plan and that the agent implements nothing, ticks no task and archives nothing, and it carries the comments that the pull request gave

#### Scenario: The task of a delivery draft
- **WHEN** the round prepares the inputs of a delivery draft, and the failed check is the review check or another check
- **THEN** the task of the agent is the text `agent_task_review` or `agent_task_check` of its check, with the item, the repository, the default branch and the log

### Requirement: Publish of a plan draft refuses a file outside the plan
`publish` of a fix round of a plan draft SHALL refuse a branch that, with the patch, changes a file
outside the change folder of the plan against the default branch, SHALL push nothing, and SHALL
name the file in the reason of the report. The report SHALL be `stopped`.

#### Scenario: A plan draft patch that changes code
- **WHEN** the agent of a plan draft commits a change of `src/devops_cli/shout.py`, a file outside the change folder
- **THEN** `publish` returns `stopped` with a reason that holds `src/devops_cli/shout.py`, the head branch of the origin holds no new commit, and the record names the result `stopped`

#### Scenario: A plan draft round that removes a file outside the plan
- **WHEN** the agent of a plan draft commits the deletion of a file outside the change folder
- **THEN** `publish` returns `repaired`, and the new head of the branch holds no such file

#### Scenario: A plan draft whose clone holds no change folder
- **WHEN** the clone of `prepare` holds no `openspec/changes/<item>-*` folder, and the agent of the plan draft commits a change of any file
- **THEN** `publish` returns `stopped` with a reason that holds that path, and pushes nothing

### Requirement: Publish of a plan draft accepts the files of the plan
`publish` of a fix round of a plan draft SHALL accept a patch that changes only `.openspec.yaml`,
`proposal.md`, `design.md`, `tasks.md` or a spec delta of the change folder, and SHALL push the
commit of the bot.

#### Scenario: A plan draft patch of its change folder
- **WHEN** the agent of a plan draft commits a change of `openspec/changes/<item>-<slug>/proposal.md` only
- **THEN** `publish` returns `repaired`, and the head branch of the origin holds one new commit of the bot

### Requirement: The stage publish and the fix round refuse the same plan paths
The stage `publish` of a plan SHALL refuse exactly the paths that the `publish` of a fix round of a
plan draft refuses, and both SHALL give the reason `stage_publish_path_refused` with the path.

#### Scenario: The same outside and plan paths at both publishes
- **WHEN** the same outside path and the same plan file are given to the plan-path rule of the stage
  `publish` and to the `publish` of a fix round of a plan draft
- **THEN** both refuse the outside path with the reason that names it, and both accept the plan file
