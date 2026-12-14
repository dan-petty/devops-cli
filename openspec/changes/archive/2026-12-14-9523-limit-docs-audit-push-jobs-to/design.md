# Design

## Context

See `proposal.md` - Why. The push path is `_handle_docs_audit_push_event`
(`src/devops_cli/server/routes/webhooks.py:270-290`). It passes `payload.commits[-1].id` as
`head` (`:288-289`). `docs_audit_unit` hashes `head or "push"` into the name
(`src/devops_cli/roadmap/steps/docs_audit.py:204`, `:213`), and `RepoRef.unit_name` hashes the
repository, the item and the input key (`src/devops_cli/github/repo_ref.py:193`).
`launch_docs_audit` catches `ClusterJobExistsError`
(`src/devops_cli/roadmap/steps/docs_audit.py:226-229`), and `ClusterJobs.create` raises it on 409
(`src/devops_cli/k8s/cluster_job_api.py:367-368`). The runner CronJob keeps a finished Job for
86400 s (`k8s/devops/cronjob-runner.yaml:36`), and `build_job` copies that field
(`src/devops_cli/k8s/cluster_job.py:326-327`). The probe builds the docs-audit unit with
`head=PROBE_KEY` (`src/devops_cli/roadmap/job_probe.py:120`), and it already names the stage and
implement probes with `PROBE_KEY` (`:108`, `:171`).

## Goals / Non-Goals

**Goals:**

- One docs-audit Job name for each repository, so a second push or a redelivered push while that
  Job exists creates no Job.
- Keep the probe's own name and the probe's dry-run behavior.
- Keep the Job size, the TTL and the weekly CronWorkflow.

**Non-Goals:**

- Add a row mode check to the push path. The Job runs in the row mode, and mode `plan` writes
  nothing.
- Delete and recreate a finished Job to audit a newer push. That needs a commit timestamp that
  `WebhookCommit` does not hold (`src/devops_cli/models/webhooks.py:133-141`).
- Use a smaller runner size. That needs its own measurement.
- Change the docs-audit step, its phases or its result line.

## Decisions

### Decision 1: Fix the input key to `push` and remove the `head` parameter

`docs_audit_unit(repo)` builds the unit with
`name=ref.unit_name(ServiceRow.DOCS_AUDIT, "push")`. `launch_docs_audit(repo, *, jobs=None)`
calls it. The webhook calls `launch_docs_audit(repo)`. The parameter is removed, not defaulted, so
a later caller cannot make the name depend on a push again; a call with `head=` raises
`TypeError`.

Why not keep a default parameter: `docs_audit_unit` already defaults `head="push"`
(`src/devops_cli/roadmap/steps/docs_audit.py:204`), and the webhook overrides it. A default keeps
the override possible. The issue asks for a name that depends on the repository alone, so the
parameter goes.

### Decision 2: Name the probe unit with `PROBE_KEY`

`probe_units` builds `docs_audit_unit(repo)` and then replaces its name with
`ref.unit_name(ServiceRow.DOCS_AUDIT, PROBE_KEY)`. This is the pattern of the stage and implement
probes (`src/devops_cli/roadmap/job_probe.py:108`, `:171`). The probe keeps a name that only the
probe uses, as `openspec/specs/roadmap-service-job-probe/spec.md` requires, and a real Job of the
repository does not turn the probe into a 409. The probe body still comes from the same builder,
so it equals the real submit except the name.

Why not call `docs_audit_unit(repo)` with no override: the probe name would equal the real push
name. The probe would get 409 while a real Job exists, and the spec requirement "the name ... is
used only by the probe" would be false.

Why not keep a probe-only `head` parameter: it is a caller-controlled input that can make the name
depend on a push again.

### Decision 3: Keep the TTL and the weekly CronWorkflow

The name stays while the Job exists. `ttlSecondsAfterFinished: 86400`
(`k8s/devops/cronjob-runner.yaml:36`) removes a finished Job after 24 h, so a repository gets at
most one push audit each 24 h. The weekly `roadmap-docs-audit` CronWorkflow
(`k8s/devops/cronworkflow-roadmap-docs-audit.yaml:1`) audits a repository that gets no push. A
push after the TTL starts the next Job.

Why not delete and recreate on a 409: `WebhookCommit` holds no `timestamp`
(`src/devops_cli/models/webhooks.py:133-141`), so the code cannot compare the commit time with
the Job creation time. It would need a new field, a delete and a create, and a race between them.
The issue's refine leaves that step out.

### Decision 4: Keep the row of the docs-audit Job

`docs_audit_unit` uses `runner_size(ServiceRow.DOCS_AUDIT)` (`src/devops_cli/roadmap/steps/docs_audit.py`),
the row of 3 CPU and 6Gi that #9813 sets from a 7-day measurement
(`src/devops_cli/roadmap/implement/implement_size.py`). The issue's second option is a smaller row.
The count limit is the fix; a smaller row removes neither the parallel runs nor the publish race.

## Rejected alternatives

- **Pass a constant head at the call site.** `RepoRef.unit_name` hashes the input key
  (`src/devops_cli/github/repo_ref.py:193`), so the name still depends on the caller. A later
  caller can pass a head again. The parameter removal makes that a `TypeError`.
- **List the Jobs before the create.** The list and the create are not atomic. Two pushes can both
  pass the list and create two Jobs. The API server already refuses the second create with 409
  (`src/devops_cli/k8s/cluster_job_api.py:367-368`), and `launch_docs_audit` catches it
  (`src/devops_cli/roadmap/steps/docs_audit.py:226-229`). A list adds a request and a race.
- **Use an Argo Workflows mutex.** The push Job is a plain Kubernetes Job (`launch_docs_audit`
  uses `ClusterJobs`, `src/devops_cli/roadmap/steps/docs_audit.py:219-229`). A mutex queues a
  second run instead of skipping it. ADR 0049 rejects names as the only guard because a new plan
  key gives a new name
  (`docs/adr/0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md:37`), and it chooses a
  name fixed by the input that makes a repeated create get 409 (`:62`). This change removes the
  changing key.
- **Delete a finished Job and create a new one on a 409.** It needs the commit time of the push.
  `WebhookCommit` has no `timestamp` (`src/devops_cli/models/webhooks.py:133-141`). It adds a
  delete, a create and a race.
- **Use a smaller runner size.** The docs-audit Job already has its own row (#9813,
  `src/devops_cli/roadmap/implement/implement_size.py`). A smaller row lowers the request of each
  Job, but it leaves the parallel runs and the mode `on` publish race. The issue gives no
  measurement for a row below it.
- **Keep a probe-only `head` parameter.** It lets a caller set the name, so the name no longer
  depends on the repository alone. The probe names its unit with `PROBE_KEY` instead, as the stage
  and implement probes do (`src/devops_cli/roadmap/job_probe.py:108`, `:171`).

## Risks / Trade-offs

- **A repository gets at most one push audit each 24 h.** The TTL keeps the name for 86400 s
  (`k8s/devops/cronjob-runner.yaml:36`). The weekly CronWorkflow covers a skipped push. If the
  owner wants more frequent push audits, a follow-up adds the delete and recreate step with a
  commit timestamp.
- **The Job name no longer names the push head.** The Job cloned the default branch with
  `--depth 1` and did not check out the pushed head (`_clone_repo`,
  `src/devops_cli/roadmap/steps/docs_audit.py:258-262`), so the head in the name never named the
  audited tree. The repository annotation and the pod's `service.instance.id` still name the
  Job's source.
- **A push that the name skips is silent.** The webhook returns 202 and creates no Job. The weekly
  run and the next push after the TTL cover the repository. This is the wanted behavior.
- **A test that asserts the old `head` behavior fails.** The change updates the docs-audit tests
  and leaves the two existing test call sites unchanged, because they pass no head.

## Migration Plan

None. The change removes an internal parameter and adds no setting or manifest. A running Job
keeps its name. The next push after the rollout gets the fixed name.

## Open Questions

None.
