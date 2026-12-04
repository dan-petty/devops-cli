## REMOVED Requirements

### Requirement: The stage job re-stages a failing draft plan once
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: The job leaves out the items it must not stage
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: The settings name the filter, the limit and the step budget
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

## ADDED Requirements

### Requirement: The job leaves out the items that it may not stage
The job SHALL leave out an item that is not Ready, holds `needs-split`, fails `roadmap-author-trust`, or depends on an open issue. It SHALL leave out a held item, whose branch is on `origin` or in a worktree. It SHALL leave out an item whose plan is on `origin/<default branch>` or archived there. The plan SHALL name each item it leaves out and say why.

#### Scenario: Items that are left out
- **WHEN** The filter names a Blocked item, an item with `needs-split`, an item opened by an account with no write access that the jobs do not trust, an item of a bot that no review approved, an item that depends on an open issue, and an item with a pushed branch
- **THEN** The plan stages none of them and gives one reason for each

#### Scenario: The plan is on the default branch and the branch is gone
- **WHEN** `origin/main` holds the folder `openspec/changes/7-stop-the-drop/`, `origin` has no branch for item 7, the record of item 7 names a merged plan pull request, and the title of item 7 gives another slug
- **THEN** The plan stages no item, and the reason for item 7 says that its plan is on `main` and names the folder

#### Scenario: The plan is on the default branch and the branch is still there
- **WHEN** `origin/main` holds the folder of item 7 and `origin` still has the staged branch of item 7
- **THEN** The plan stages no item, and item 7 has one reason

#### Scenario: The change is archived
- **WHEN** `origin/main` holds the folder `openspec/changes/archive/2026-10-28-7-stop-the-drop/`
- **THEN** The plan leaves out item 7 and the reason says that its change is archived on `main`

#### Scenario: The issue is closed
- **WHEN** The folder of item 7 is on `origin/main` and item 7 is closed
- **THEN** The plan holds no reason for item 7, because the job reads open items only

#### Scenario: A stale record and no plan on the default branch
- **WHEN** The record of item 7 names a merged plan pull request and a branch that is gone, and `origin/main` holds no folder for item 7
- **THEN** The plan stages item 7 again

#### Scenario: Two planned items
- **WHEN** `origin/main` holds the folders of items 7 and 8, and both are Ready bugs
- **THEN** The plan leaves out both, each with its own reason

### Requirement: The settings name the filter and the limit
The settings `roadmap.stage.filter` and `roadmap.stage.limit` SHALL set what the stage job takes. Each SHALL have the variable `DEVOPS_CLI_ROADMAP_STAGE_FILTER` or `DEVOPS_CLI_ROADMAP_STAGE_LIMIT`. The defaults SHALL be the filter `status=ready` and the limit 3. The ConfigMap of the Service SHALL hold the default filter.

#### Scenario: The defaults
- **WHEN** no config file and no variable sets a `roadmap.stage` setting
- **THEN** the filter and the limit are the defaults above

#### Scenario: A config file and a variable
- **WHEN** the config file sets `roadmap.stage.limit` to 1 and the variable `DEVOPS_CLI_ROADMAP_STAGE_FILTER` holds `status=ready,type=feature`
- **THEN** the limit is 1 and the filter is `status=ready` and `type=feature`

#### Scenario: A round uses the settings
- **WHEN** the filter is `type=feature` and the limit is 1, and the roadmap holds two Ready features and a Ready bug
- **THEN** a round of the `stage` row plans the first feature only

#### Scenario: The ConfigMap
- **WHEN** the ConfigMap of the Service is rendered and loaded as settings
- **THEN** its stage filter equals the default filter
