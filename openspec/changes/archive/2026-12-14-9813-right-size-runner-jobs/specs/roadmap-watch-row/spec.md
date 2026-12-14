## MODIFIED Requirements

### Requirement: The watch row starts a fix-conflict Job from its due predicate
The watch row SHALL start one `fix-conflict` Job through the shared `job_launcher` seam when `due_steps` returns `DueStep.FIX_CONFLICT` for an unclaimed, unstopped bot pull request with a `CONFLICT` verdict and no live unit, writing no due mark. A pull request that a person wrote SHALL receive one conflict comment and no Job.

#### Scenario: An unclaimed bot pull request with a conflict starts a Job
- **WHEN** `watch_round` evaluates a bot pull request with `PRVerdict.CONFLICT` and no owner label or claim while `roadmap.fix_conflict.mode` is `on`
- **THEN** the launcher creates one `devops-cli-runner` Job named from `RepoRef.unit_name(FIX_CONFLICT, "<pr>:<base>:<head>", item)` using the row of the fix-conflict Job (`runner_size`, 1 CPU with 512Mi) and args holding `roadmap step fix-conflict` with `--pull N` and `--confirm`

#### Scenario: A second create of the same conflict unit returns 409
- **WHEN** the launcher attempts to create a `fix-conflict` Job whose `<pr>:<base>:<head>` unit already exists
- **THEN** `ClusterJobExistsError` (`409`) is handled as `existed` and the cluster retains one Job

#### Scenario: A person pull request or claimed bot pull request gets no Job
- **WHEN** a person pull request or an owner-claimed bot pull request has `PRVerdict.CONFLICT`
- **THEN** a person pull request gets one conflict comment and no Job, and a claimed bot pull request gets neither comment nor Job

#### Scenario: Plan mode writes zero GitHub requests
- **WHEN** `watch_round` launches a `fix-conflict` unit with `roadmap.fix_conflict.mode` set to `plan`
- **THEN** zero GitHub write requests occur and the Job args omit `--confirm`

#### Scenario: Workflow documentation and glossary describe the fix-conflict Job
- **WHEN** `docs/ROADMAP_WORKFLOW.md` and `CONTEXT.md` describe conflict handling and Step jobs
- **THEN** they state that the watch row starts a `fix-conflict` Job from its due predicate with no due mark
