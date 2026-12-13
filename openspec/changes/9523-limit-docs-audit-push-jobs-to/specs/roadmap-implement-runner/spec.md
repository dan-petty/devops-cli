## MODIFIED Requirements

### Requirement: A lost run of a runner Job gets its next attempt only from its row
A runner Job SHALL run its pod once, with `backoffLimit: 0` and no `podFailurePolicy`, because its `publish` can write to GitHub. `docs/SERVICE_PATTERNS.md` (rule RL4) and `docs/CLUSTER.md` (Runner Jobs, **A lost run**) SHALL say that a lost run gets a new Job only from the row of its job, and SHALL say which row gives none.

#### Scenario: A pod that a preemption stopped
- **WHEN** the scheduler preempts the pod of a runner Job
- **THEN** the Job fails with no new pod, and the row of the job decides whether a new Job starts

#### Scenario: The rows that start a new Job
- **WHEN** a person reads **A lost run** in `docs/CLUSTER.md`
- **THEN** it names `implement` by the stop of the kind `job` with the action `retry`, `fix-checks` and `fix-conflict` by the outcome `none`, `docs-audit` by the weekly CronWorkflow, or by the next push after its Job is gone (the Job name depends on the repository alone and the Job keeps it for 24 h), and `infra-plan` by the next head

#### Scenario: The row that starts none
- **WHEN** a person reads **A lost run** in `docs/CLUSTER.md`
- **THEN** it says that `infra-apply` gets no new attempt, because a lost run leaves its node cordoned

#### Scenario: The documents agree with the admission policy
- **WHEN** a person reads rule RL4 and the admission policy `roadmap-service-jobs`
- **THEN** RL4 names no `podFailurePolicy` for a runner Job, and the policy refuses one
