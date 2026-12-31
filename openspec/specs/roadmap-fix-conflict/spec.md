# roadmap-fix-conflict Specification

## Purpose
How the roadmap step `fix-conflict` settles merge conflicts on topic branches of bot pull requests: admission bounds, tier 1 deterministic resolution, verification, and runner job integration.

## Requirements

### Requirement: A conflict on a release path stops with class conflict
When any conflicted path is a release path, the step SHALL NOT attempt automated resolution and SHALL stop with failure class `conflict`. A release path is `CHANGELOG.md`, a file of release-please (`.release-please-manifest.json`, `release-please-config.json`, `.release-please*`), or `pyproject.toml` when its `version =` line conflicts. The `version =` line of a package in `uv.lock` is none. The plan and the round SHALL ask one check (`release_conflict`), so the plan names the same stop.

#### Scenario: A conflict on a release path stops with class conflict
- **WHEN** a conflict occurs on `CHANGELOG.md` or a release manifest
- **THEN** the step halts with failure class `conflict`

#### Scenario: The plan and the round agree on a version line
- **WHEN** the side of the pull request in a conflict of `pyproject.toml` holds its `version =` line
- **THEN** the plan says `stop on the release path`, and a confirmed round stops and runs no fixer

#### Scenario: The version line of a package in uv.lock
- **WHEN** the side of the pull request in a conflict of `uv.lock` holds the `version =` line of a package, and the pull request also adds a file
- **THEN** the plan says that tier 1 takes the default branch, and a confirmed round takes the `uv.lock` of the default branch, runs `uv lock` once, and pushes the branch with the added file as its one change

### Requirement: Strict validation runs before push
Before any push of a resolved branch, the step SHALL run `openspec validate --specs --strict`. If validation fails, the step SHALL NOT push the branch. The step runs no other check before the push.

#### Scenario: The strict validation runs before each push
- **WHEN** conflicts are resolved on a branch
- **THEN** `openspec validate --specs --strict` runs before `git push`

### Requirement: Tier 1 runs only in a runner Job
Tier 1 runs code of the checkout (`uv lock`), so the step `fix-conflict` SHALL rebase, run tier 1 and push only with `--confirm`. The command SHALL clear the dumpable flag of its process first, and then accept `--confirm` only in a runner Job (`require_runner`), or in the agent phase of one (`require_agent_runner`). Without `--confirm` the step SHALL return `planned`, and SHALL run no code of the checkout, push nothing and write no record.

#### Scenario: Without --confirm the step gives its plan
- **WHEN** the step runs without `--confirm` on a bot pull request that conflicts with the default branch
- **THEN** it returns `planned` with the conflicted files, runs no fixer of tier 1, pushes nothing and writes no record

#### Scenario: A plan on a host with no App
- **WHEN** the step runs without `--confirm` on a host with no `service.github_app.slug`
- **THEN** it returns `planned`, as its clone makes no check of the authors, which needs the App

#### Scenario: --confirm outside a runner Job runs no step
- **WHEN** the command runs with `--confirm` outside a runner Job
- **THEN** it stops with the error of the runner check before the step

#### Scenario: A confirmed round hardens its process first
- **WHEN** the command runs with `--confirm` in a runner Job
- **THEN** it calls `deny_environment_reads`, then the runner check, and only then the step

### Requirement: The step runs on the phases prepare, agent and publish
With `--confirm`, the step SHALL take `--phase prepare|agent|publish` and `--work` (#8540); in a runner, no `--phase` or `--phase all` SHALL exit 2. `prepare` SHALL admit the round and clone the head branch (`clone_branch`). `agent` SHALL make no GitHub call. `publish` SHALL push the patch from a new repository on `onto` with a lease on the judged head, only with a commit past the default branch.

#### Scenario: A setting that tier 1 writes changes no push
- **WHEN** in a runner Job, tier 1 writes a `pre-push` hook, `remote.origin.pushurl`, `remote.origin.receivepack`, a `url.<base>.insteadOf` rule, or a `reference-transaction` hook that refuses an update of a remote-tracking ref into the clone
- **THEN** the round ends `resolved`, the push goes to the repository on GitHub, and no program that tier 1 wrote runs

#### Scenario: No commit past the default branch
- **WHEN** tier 1 takes the default branch for each change of the pull request
- **THEN** the round fails with `The rebase left no commit past the tip of the default branch`, and the head branch does not change

#### Scenario: A merge of the default branch is no commit of a person
- **WHEN** the bot merged the default branch into the head branch
- **THEN** the authors of the pull request leave out the clean merge (`person_authors`), and the plan names the conflict

#### Scenario: The three phases on one run folder
- **WHEN** `prepare`, `agent` and `publish` run one after the other on one run folder for a conflict of a generated document
- **THEN** the agent phase makes no GitHub call, and `publish` returns `resolved` with the pushed head and one round

#### Scenario: A claim after a stop of the agent
- **WHEN** the agent phase stops on a conflict that no rule settles, and a person then claims the item
- **THEN** `publish` returns `stopped` with the reason of the agent

#### Scenario: A phase with no run folder
- **WHEN** the command runs `--phase agent` or `--phase publish` with `--confirm` and no `--work`
- **THEN** the command exits 1

### Requirement: Tier 1 settles generated documents and the lockfile
In the agent phase, the step SHALL settle each stop of the rebase with the shared rules (`rebase_onto`). It SHALL take the default branch's side for generated documents and `uv.lock` (`git checkout --ours`, or `git rm` when that side has no file) and run `uv lock` for the lock file. It SHALL run no document generator of the repository.

#### Scenario: A generated document that the default branch deleted
- **WHEN** the default branch deleted a generated document that the pull request changed
- **THEN** the step runs `git rm` for it, continues, and the pushed result has no such document

#### Scenario: A generated document that both sides renamed
- **WHEN** the default branch and the pull request rename a generated document to two names
- **THEN** the pushed result holds only the name of the default branch

#### Scenario: A generated docs and lockfile conflict is resolved
- **WHEN** a conflict occurs on a generated command reference and on `uv.lock`
- **THEN** the step takes the base branch version, runs `uv lock`, and no git call of the step sets an environment variable

### Requirement: The plan names what a confirmed round does
Without `--confirm`, the reason of the plan SHALL sort the conflicted paths with `is_rule_path`. It SHALL name a stop when `roadmap.fix_conflict.tier1_mode` is not `on` or `release_conflict` holds, name taking the default branch when every path passes `is_rule_path`, and name tier 1 rules plus the model conflict step when any path does not pass `is_rule_path`.

#### Scenario: The plan of a conflict that tier 1 does not settle
- **WHEN** the step runs without `--confirm` on a conflict of a source file with `tier1_mode` `on`
- **THEN** the reason does not start `Plan: stop` and names the model conflict step

#### Scenario: The plan of an archive conflict
- **WHEN** the step runs without `--confirm` on a conflict of an OpenSpec archive file (`openspec/changes/archive/x/tasks.md`) with `tier1_mode` `on`
- **THEN** the reason starts `Plan: take the default branch for these files`

### Requirement: A round counts and gives back the judged head
`prepare` SHALL add one to the rounds of the record when it gives a round to the agent phase, so a round counts also when the agent phase writes no outcome. `publish` SHALL write the result, a refusal too, and add no round. A round that does not end `resolved`, also on an error, SHALL abort the rebase, reset the clone to the judged head, and push nothing. A failed git call or program of tier 1 is a stop; any other error goes on after the cleanup.

#### Scenario: A git call of the round that fails
- **WHEN** a git call of tier 1 fails
- **THEN** the round stops with the error of git, the stop is recorded, and the head branch does not change

#### Scenario: Each round counts
- **WHEN** a round fails the strict validation, leaves no commit past the default branch, or the remote refuses its push
- **THEN** the rounds of the record rise by one

#### Scenario: A program of tier 1 that fails
- **WHEN** `uv lock` exits with a status that is not 0
- **THEN** the reason of the stop holds the exit status and the last lines of the output of the program, masked

#### Scenario: A program of tier 1 that runs out of time
- **WHEN** `uv lock` runs out of time, so that the agent phase writes no outcome
- **THEN** the error goes on, the rounds of the record rise by one, and the head branch does not change

#### Scenario: A head that moves before the push
- **WHEN** the head of the pull request moves while the agent phase runs
- **THEN** `publish` refuses the push, records the refusal, and the rounds of the record rise by one

### Requirement: Unsettled model conflicts stop with class conflict
When deterministic rules and the shared model conflict resolver do not settle every conflict in the agent phase of `fix-conflict`, `implement`, or `fix-checks`, the round SHALL abort the rebase, report failure class `conflict` with the cause in the reason, and push nothing. The cause is the reason of the model, the error of the model call, such as its output limit, or the reason of git.

#### Scenario: Model returns no resolution
- **WHEN** a test runs the agent phase on a source-file conflict and the fake model returns unresolved
- **THEN** the rebase aborts, the round ends stopped with failure class `conflict` and the reason of the model, and no push occurs

#### Scenario: The output limit cuts the reply
- **WHEN** the call of the model ends at its output token limit
- **THEN** the reason of the stop names that limit

### Requirement: Fix-conflict mode is on in the cluster ConfigMap
`k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` SHALL set `roadmap.fix_conflict.mode` to `"on"` beside `fix_checks`, with a comment citing owner decision D9 in `#5482`.

#### Scenario: The k8s validators accept the ConfigMap
- **WHEN** `kubeconform` and `kube-linter` run on `k8s/devops/configmap.yaml`
- **THEN** both exit 0 with no finding

### Requirement: Pending post-merge release verification
A person SHALL merge the pull request on or after 2026-12-12 18:28 UTC, after which an agent SHALL verify `roadmap.fix_conflict.mode` is `on` in the cluster and confirm one `on`-mode `fix_conflict` Job result line in Loki.

#### Scenario: Live mode and first conflict resolution after release
- **WHEN** the change deploys after merge on or after 2026-12-12 18:28 UTC
- **THEN** `devops config get roadmap.fix_conflict.mode` returns `on` and one `fix_conflict` Job settles a conflicting bot pull request without starting a second Job

### Requirement: The step admits trusted same-repo pull requests and enforces bounds
The step `fix-conflict` SHALL admit open same-repo PRs targeting the default branch from trusted authors (`OWNER`, `MEMBER`, `COLLABORATOR`) and bots, regardless of `owner/*` labels or person commits. It SHALL refuse forks, untrusted authors, non-default base branches, stopped items (`implement.stopped`), and head mismatches. It SHALL enforce a soft cap of 2 rounds, a hard cap of 4 rounds, and at most one model round per `<base>:<head>`.

#### Scenario: A trusted person pull request with person commits is resolved
- **WHEN** `fix-conflict --confirm` runs on a same-repo pull request authored by a trusted person with person-authored commits and an `owner/human` label
- **THEN** the step rebases the branch onto the default branch and pushes the resolved single commit with `--force-with-lease`

#### Scenario: A fork or untrusted author pull request is refused
- **WHEN** `fix-conflict` runs on a fork pull request or a pull request authored by an untrusted external account
- **THEN** the step refuses the pull request and makes no changes

#### Scenario: A stopped item is refused
- **WHEN** the item holds `implement.stopped`
- **THEN** the step refuses the pull request and does not modify the branch

#### Scenario: Caps enforce round limits
- **WHEN** a pull request reaches 4 rounds or exceeds the soft cap without reducing conflicted files
- **THEN** the step halts further attempts

### Requirement: A fix-conflict unit follows the lost rule of a fix round
The fix-conflict row SHALL use the lost rule of `roadmap-fix-checks` for the next attempt of a unit. An outcome `none` with no failure class or with a class whose action in `ACTION_BY_CLASS` is `retry` SHALL get the next attempt after the wait and within `roadmap.implement.continuations_per_item`. An outcome `none` with a class whose action is another action, such as `oom` with `raise_limit`, SHALL end the unit.

#### Scenario: A fix-conflict unit that ended for its memory gets no next attempt
- **WHEN** the Job of a fix-conflict unit ended with no result line and the end of its pod gives the class `oom`
- **THEN** the watch row records the outcome `none` and the class `oom`, and it creates no other Job for that unit after the wait

#### Scenario: A fix-conflict unit with a retry-class failure gets its next attempt
- **WHEN** the Job of a fix-conflict unit ended with no result line and the end of its pod gives the class `ci_infra`
- **THEN** the watch row creates attempt 2 after the wait

### Requirement: A stop for a conflict names the class of the last fix-conflict round
When the last attempt of the fix-conflict unit of the head had a failure class, the stop of a delivery draft for the conflict SHALL have that class and its action left in `ACTION_BY_CLASS`, and its comment SHALL name the two. With no such class the stop SHALL have the class `conflict`.

#### Scenario: A fix-conflict unit that ended for its memory stops the item
- **WHEN** the fix-conflict unit of a delivery draft ended with the outcome `none` and the class `oom`
- **THEN** the item gets one stop with the class `oom`, and its stop comment names `oom` and `raise_limit`

### Requirement: A retry restarts an ended fix-conflict unit
When a comment `implement: retry` clears a stop, the clear SHALL restart the count of attempts of each fix-conflict unit of the item that ended without resolving, with the same rule as an ended fix-checks unit. The clear SHALL keep a fix-conflict unit whose outcome resolved. The next watch row round SHALL create the next attempt as a new Job.

#### Scenario: A retry starts one new fix-conflict Job
- **WHEN** a delivery draft head conflicts with its base, has one failed required check, its fix-conflict unit ended without resolving, and `implement: retry` cleared the stop
- **THEN** the next watch row round creates one new fix-conflict Job for that head, the following round creates no second Job, and the item is not stopped again

#### Scenario: A second end of the restarted unit stops the item again
- **WHEN** the restarted fix-conflict unit ends a second time with the failure class `oom` in a watch-row test
- **THEN** the next watch row round sets the item to `Blocked` with the class `oom` and one new stop comment

#### Scenario: A resolved fix-conflict unit stays resolved
- **WHEN** the fix-conflict unit of the head and base holds the outcome `resolved` or `no_conflict`, and `implement: retry` clears the stop
- **THEN** the clear keeps that unit and the next watch row round creates no fix-conflict Job for it

### Requirement: Conflict end uses the unit record
The watch row SHALL decide whether a fix-conflict unit ended from `fix_conflict.units` for `<pull>:<base>:<head>`. It SHALL NOT compare `fix_conflict.key` with `<base branch>:<head>` and SHALL NOT decide the end from `fix_conflict.result`.

#### Scenario: A non-resolved unit record ends the conflict
- **WHEN** `fix_conflict.key` holds `<base commit>:<head>`, `fix_conflict.result` is `failed`, and the unit record for `<pull>:<base branch>:<head>` holds the outcome `failed`
- **THEN** `conflict_unit_ended` returns true

#### Scenario: A resolved unit record is not ended by the key
- **WHEN** `fix_conflict.key` holds `<base branch>:<head>` or `<base commit>:<head>`, `fix_conflict.result` is `failed`, and the unit record for `<pull>:<base branch>:<head>` holds the outcome `resolved`
- **THEN** `conflict_unit_ended` returns false
