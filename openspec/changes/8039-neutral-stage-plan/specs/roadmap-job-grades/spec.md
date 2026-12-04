## MODIFIED Requirements

### Requirement: The report reads the result lines of the Service and the Job pods, in both forms
Each query of `devops roadmap eval grades` SHALL select the containers `service`, `stage`, `prepare` and `publish` of `devops`, SHALL count only a line that starts with `roadmap job result:` after the parse, and SHALL parse a JSON line by its `message` field and a plain line as it is. A plain line SHALL NOT make Loki refuse a query. The base of the queries SHALL be one constant, and each query of the dashboard row `Roadmap Job Success` SHALL start with it.

#### Scenario: A JSON line of the Service and plain lines of two Job pods
- **WHEN** Loki holds one JSON line of the Service with `job=implement`, and one plain line on stderr of a stage Job pod with `job=stage`
- **THEN** the report gives 1 attempt to each of `implement` and `stage`

#### Scenario: A line in the log of a runner pod
- **WHEN** Loki also holds a plain result line in the container `runner` of a Job pod
- **THEN** the report does not count that line

#### Scenario: The dashboard reads the same lines
- **WHEN** a panel of the row `Roadmap Job Success` reads the result lines
- **THEN** its query starts with the base of the report

### Requirement: One workflow label records each verdict of a bot pull request
The package SHALL declare the workflow labels `verdict/mergeable`, `verdict/fix-implementation`, `verdict/discard-plan`, `verdict/discard-implementation` and `verdict/issue-changed`. A plan pull request SHALL read `verdict/fix-implementation` and `verdict/discard-plan`, and a delivery pull request SHALL read `verdict/fix-implementation` and `verdict/discard-implementation`. Both kinds SHALL read `verdict/mergeable` and `verdict/issue-changed`.

#### Scenario: The verdict labels of each kind
- **WHEN** the verdict labels of a plan and of a delivery are read
- **THEN** the plan reads `verdict/mergeable`, `verdict/fix-implementation`, `verdict/discard-plan` and `verdict/issue-changed`, the delivery reads `verdict/mergeable`, `verdict/fix-implementation`, `verdict/discard-implementation` and `verdict/issue-changed`, and each label is a workflow label

### Requirement: Six verdict labels in docs
ADR 0021 Status History and `github_project_management.md` SHALL list all five verdict labels (`verdict/mergeable`, `verdict/discard-plan`, `verdict/issue-changed`, `verdict/fix-implementation`, and `verdict/discard-implementation`), and ADR 0021 Status History SHALL note that `plan/needs-fix` is out of date while preserving the accepted body hash.

#### Scenario: Documents match VERDICT_LABELS
- **WHEN** a test compares every label key in `VERDICT_LABELS` against ADR 0021 Status History and `github_project_management.md`
- **THEN** all five labels appear in both files and ADR 0021 Status History records that `plan/needs-fix` was replaced


## REMOVED Requirements

### Requirement: One fix-plan label constant
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: The first verdict label scores a bot pull request
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: The report gives the verdict score beside the attempt ratio
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

## ADDED Requirements

### Requirement: The first verdict label scores a bot pull request by its kind
A bot pull request whose title at its first verdict label event starts with `docs(spec): plan #` or `docs(openspec): plan #` SHALL score stage; others SHALL score implement. The search SHALL read `LABELED_EVENT` and `RENAMED_TITLE_EVENT` (`previousTitle`) with `pageInfo.hasNextPage` in one `timelineItems` call and raise `GitHubUnreadError` on overflow. Unlabeled PRs SHALL use the current title, and cross-kind first labels SHALL stay unscored.

#### Scenario: A plan that needs a fix and then can merge
- **WHEN** the label events of a plan pull request are `type/docs`, `verdict/fix-implementation` and `verdict/mergeable`, in this order, and the step `fix-checks` removed `verdict/fix-implementation`
- **THEN** the verdict of the plan is needs fix

#### Scenario: The old label
- **WHEN** the label events of a plan pull request are `plan/needs-fix` and `verdict/mergeable`
- **THEN** the verdict of the plan is mergeable

#### Scenario: Plan verdict before rename
- **WHEN** a bot pull request opens with a plan title, gets `verdict/mergeable`, and later renames to a delivery title
- **THEN** `read_bot_pulls` returns `PullKind.PLAN` with `Verdict.MERGEABLE` and counts it for stage

#### Scenario: Delivery verdict after rename
- **WHEN** a bot pull request opens with a plan title, renames to a delivery title, and gets `verdict/fix-implementation`
- **THEN** `read_bot_pulls` returns `PullKind.DELIVERY` with `Verdict.NEEDS_FIX` and counts it for implement

#### Scenario: More than one page of timeline events
- **WHEN** GitHub returns `timelineItems.pageInfo.hasNextPage` as true on a pull request
- **THEN** `read_bot_pulls` raises `GitHubUnreadError` naming the pull request number and timeline page limit

### Requirement: The report gives the verdict score and the attempt ratio
For the stage and implement rows the report SHALL give the pull requests, the open and the unscored ones, the count and the share of each verdict over the pull requests with a verdict, the attempt ratio `p`, and the verdict score `(mergeable + w × needs fix) / (mergeable + needs fix + discards)`, where `w` is `roadmap.verdict_partial_score` (default 0.5). Issue changed SHALL stay out of the score.

#### Scenario: The score of stage
- **WHEN** the plan pull requests of the window have the first verdicts mergeable, mergeable, needs fix, discard plan and issue changed, and one plan has no verdict
- **THEN** the stage row gives 6 pull requests, 1 open, the share 0.4 of mergeable, and the score 0.625

#### Scenario: The partial score setting
- **WHEN** `roadmap.verdict_partial_score` is 1 and the plan pull requests have the first verdicts mergeable and needs fix
- **THEN** the stage score is 1.0
