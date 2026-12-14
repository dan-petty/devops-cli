# Proposal

## Why

Each default-branch push that changes `*.md` or `docs/**` starts a docs-audit runner Job
(`_handle_docs_audit_push_event`, `src/devops_cli/server/routes/webhooks.py:270-290`). The Job
name is derived from the last commit ID, so each push and each redelivered push gets a new name
and a new Job. In mode `on`, two publish phases of one repository can also plan the same create.
#9523 asks for one Job of a repository at a time.

## What Changes

- The docs-audit push unit takes no push head. `docs_audit_unit` and `launch_docs_audit` derive
  the Job name from the repository and the constant input key `push`.
- The push webhook calls `launch_docs_audit(repo)` with no head. A push while the Job name of the
  repository exists gets 409, and the existing `ClusterJobExistsError` catch returns the name and
  creates no Job.
- The Service job probe keeps a name of its own: it names its docs-audit unit with
  `RepoRef.unit_name(ServiceRow.DOCS_AUDIT, PROBE_KEY)`, as it names the stage and implement
  probes.
- The change carries a spec delta, because the Service's behavior on a push is observable.
- No public interface changes. The internal `head` parameter of `docs_audit_unit` and of
  `launch_docs_audit` is removed.
- The Job TTL keeps the name for 86400 s after the Job ends, so a repository gets at most one
  push audit each 24 h. The weekly CronWorkflow `roadmap-docs-audit` covers a skipped push.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-runner`: the requirement "A lost run of a runner Job gets its next attempt
  only from its row" says that a lost `docs-audit` Job gets a new attempt from the weekly
  CronWorkflow, or from the next push after the Job is gone.
- `docs-audit-schedule`: the requirement "Docs push webhook launches one DOCS_AUDIT runner Job"
  changes to at most one Job of a repository, and a new requirement fixes the docs-audit push Job
  name to the repository.

## Impact

- Code: `src/devops_cli/roadmap/steps/docs_audit.py`,
  `src/devops_cli/server/routes/webhooks.py`, `src/devops_cli/roadmap/job_probe.py`.
- Tests: `tests/roadmap/steps/test_roadmap_step_docs_audit.py`,
  `tests/server/test_server_docs_audit_push.py`,
  `tests/roadmap/test_roadmap_job_probe.py` (a new test: the docs-audit probe name differs from
  the push Job name). No change to `tests/roadmap/test_runner_unit_args.py`; it calls the builder
  with no head.
- Documents: `docs/ROUTINE_TASKS.md` (the push trigger text) and `docs/CLUSTER.md` (**A lost
  run**: after a lost run, the next push gets a new Job only when the old Job is gone).
- No dependency, manifest or cluster change. The Job size stays `runner_size(ServiceRow.DOCS_AUDIT)`, the row of 3 CPU and 6Gi (#9813).

## Feasibility

- The premise holds on the branch. `git grep -n "docs_audit_unit\|launch_docs_audit" -- src
  tests` shows two definitions (`src/devops_cli/roadmap/steps/docs_audit.py:204` and `:218`) and
  four call sites (`src/devops_cli/roadmap/job_probe.py:120`,
  `src/devops_cli/server/routes/webhooks.py:289`,
  `tests/roadmap/steps/test_roadmap_step_docs_audit.py:1075`,
  `tests/roadmap/test_runner_unit_args.py:31`). Each call site is handled: the webhook stops
  passing the head, the probe names its own unit, and the two tests already pass no head.
- `docs_audit_unit` defaults `head` to `"push"` and hashes `head or "push"`
  (`src/devops_cli/roadmap/steps/docs_audit.py:204`, `:213`). `RepoRef.unit_name` hashes the
  repository, the item and the input key (`src/devops_cli/github/repo_ref.py:193`). The webhook
  passes the last commit ID (`src/devops_cli/server/routes/webhooks.py:288-289`). Thus each head
  gives a new name.
- The API server refuses a second create of a name with 409, and `ClusterJobs.create` raises
  `ClusterJobExistsError` (`src/devops_cli/k8s/cluster_job_api.py:367-368`). `launch_docs_audit`
  catches that error and returns the name (`src/devops_cli/roadmap/steps/docs_audit.py:226-229`).
- `k8s/devops/cronjob-runner.yaml:36` sets `ttlSecondsAfterFinished: 86400`. `build_job` copies
  the `jobTemplate.spec` of the CronJob, so the Job keeps the name for 86400 s after it ends
  (`src/devops_cli/k8s/cluster_job.py:299-330`). `k8s/devops/cronworkflow-roadmap-docs-audit.yaml:1`
  schedules the weekly run.
- `WebhookCommit` has no `timestamp` field (`src/devops_cli/models/webhooks.py:133-141`). A
  delete-and-recreate step on a 409 would need that field, so the change does not add it.
- `RUNNER_SIZES` is a ladder of 3 rows, and `runner_size(ServiceRow.DOCS_AUDIT)` gives the docs-audit
  Job its own row of `3` CPU and `6Gi` from a 7-day measurement (#9813,
  `src/devops_cli/roadmap/implement/implement_size.py`). The issue gives no other measurement for a
  smaller row, so the change keeps that row.
- The live counts in the issue (60 Jobs, 51 devops-cli Jobs, 12 in one hour, 3 parallel) are the
  issue's evidence and are not reproducible offline. The code path that makes a new name for each
  head is confirmed at the cited lines.
- The issue cites `src/devops_cli/k8s/cluster_job_api.py:353-355` for the 409. The 409 branch is
  at `:367-368` on this branch.

## Existing Tool Considered

No open, maintained tool limits plain Kubernetes Jobs to one for each repository. The
alternatives check of 2026-12-12 gives the verdict `none` with no tool. Its block lists 10
searches and two tools: Argo Workflows and the Kubernetes client. An Argo mutex queues a second
run instead of skipping it, and the push Job is a plain Kubernetes Job (`launch_docs_audit` uses
`ClusterJobs`, `src/devops_cli/roadmap/steps/docs_audit.py:219-229`). The change uses the API
server 409 on a duplicate name and the `ClusterJobExistsError` catch that already exists. It adds
no module and no dependency.

The change deletes the `head` parameter of `docs_audit_unit` and of `launch_docs_audit`, the
`head or "push"` expression, and the `head = payload.commits[-1].id ...` local of the webhook. The
issue body writes the cost of this internal code as about 50k agent tokens and 1 hour.

This change fits one pull request.
