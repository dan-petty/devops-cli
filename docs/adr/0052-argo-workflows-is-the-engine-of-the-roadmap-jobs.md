---
status: accepted
date: 2026-12-05
decision-makers: [owner]
issue: 8534
tracker: 5233
supersedes: ["0008"]
kind: tool
body-hash: 8947b0e61c2c4e2a7ee6dacadbe36babfee66bf42bca81c3ad57e56bce0e32bf
---

# Argo Workflows is the engine of the roadmap jobs

## Context and Problem Statement

The owner chose Argo Workflows for the queued and scheduled work of the roadmap Service on 2026-10-09 (#1535). [ADR 0008](0008-argo-workflows-run-the-roadmap-jobs-after-a-measured-go.md) recorded the choice on 2026-10-23 with a measurement plan. On 2026-11-11 the owner recorded the go on #1535: the warm p95 was 11 seconds, against a limit of 30 seconds. The body of ADR 0008 is the plan of that measurement, and many of its facts are out of date. The controller now runs the Workflows of namespace `devops` (#4566). The environment files moved to dan-petty/homelab (#7290). WorkflowTemplate `devops-cli-noop` replaces the measured template `devops-cli-version` (#4566, #8462). The decision stays. This record writes again each rule and each rejected option that stays in force, and it gives each value to the environment.

## Decision Drivers

- Queued and scheduled work must not stop when the Service restarts.
- Queued work waits with no loss during the hold until the GraphQL rate limit resets.
- Use a maintained open tool and standard Kubernetes objects before custom code (AGENTS.md rule 3; owner, 2026-11-27).
- Keep each tool replaceable behind a standard interface (`docs/SERVICE_PATTERNS.md`, TL2; owner, 2026-11-13).
- The controller gets only the permissions of the namespace that it manages.
- A version or a digest lives only in the manifest that its package manager owns (owner, 2026-11-19, #4363).
- The product base stays strict for each environment. Only the environment repository relaxes it (owner, 2026-11-30).

## Considered Options

- **Argo Workflows with namespaced permissions**: chosen.
- **DBOS Transact in-process**: rejected, because it has no queue pause for the GraphQL hold.
- **RQ on Valkey**: rejected, because it needs a persistent Valkey and about 16 worker processes.
- **Temporal and Hatchet**: rejected, because each needs a new PostgreSQL database and 3 to 6 pods.
- **Celery, Dramatiq, Taskiq, Prefect, Restate, Inngest, Huey, SAQ, arq and APScheduler 4**: rejected, because none gives the order for each repository, the GraphQL hold and the durable queue that #1535 needs.
- **A hand-written engine in the Service**: rejected, because queued work stays in memory.
- **A cluster-wide controller**: rejected, because it watches each namespace with a ClusterRole.
- **Full CRDs from the hook Job of the chart**: rejected, because its ClusterRole can change each CRD of the cluster.
- **An argo-server that can write**: rejected, because the user interface needs only read verbs.

## Decision Outcome

Chosen option: "Argo Workflows with namespaced permissions", because it gives mutexes, semaphores, schedules and retries with no database. It is a graduated CNCF project. Argo CD, which deploys the cluster, comes from the same project.

- Argo Workflows runs the queued and scheduled work of the roadmap. [ADR 0049](0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md) holds the units, the `due_jobs` function and the semaphores. Each job moves from a plain Job to a WorkflowTemplate in an item of its own (#4517).
- The controller manages only the namespace that the environment names (`--namespaced` and `--managed-namespace`). It gets a Role there, and no ClusterRole.
- The controller runs only a Workflow that references a WorkflowTemplate (`templateReferencing: Strict`).
- Each WorkflowTemplate sets `activeDeadlineSeconds`, `podGC` and `ttlStrategy`.
- Each WorkflowTemplate names the command of its container (`command: [devops]`), because the controller does not reach a registry to read the entrypoint of the image. This rule stays from ADR 0008.
- The controller runs in its own namespace under Pod Security `restricted`, behind the default network perimeter that the environment repository gives each namespace. This rule stays from ADR 0008.
- Locks are Argo mutexes. Caps are semaphores in a ConfigMap. Schedules are CronWorkflows.
- The chart installs only its minimal CRDs, and keeps them after an uninstall.
- When the environment turns on argo-server, the server gets read verbs only.
- The environment repository holds the chart version, the image tags and digests, the replicas and the resources. Renovate moves the versions and the digests.

### Consequences

- Good, because a restart of the Service loses no queued work: each Workflow is a Kubernetes object.
- Good, because the product base holds rules only, and the environment changes a value with no new record.
- Bad, because each job is a pod, and a pod start adds seconds. WorkflowTemplate `devops-cli-noop` measures this cost.
- Bad, because no check refuses a WorkflowTemplate that has no deadline, pod GC or TTL, and no check runs `argo lint`. Review holds these rules until #8539 adds the checks.

### Confirmation

- The `kubeconform` hook of `.pre-commit-config.yaml` validates the build of `k8s/devops` against the CRD schemas of the Argo kinds. The CI job Static Analysis runs it with `make lint`.
- WorkflowTemplate `devops-cli-noop` measures the start time and the mutex hold (`k8s/README.md`, Argo Workflows).
- A live `kubectl auth can-i` check of the controller account shows that it has no permission outside the namespace that it manages.

## Leaving the Tool

Interface: the Kubernetes API and an OCI image. A job is one `devops` command, and a roadmap step is `devops roadmap step <name>` with the exit codes of ADR 0049. One launcher seam starts the Job of each Service row (`src/devops_cli/roadmap/job_launcher.py`), the CronWorkflows start the scheduled jobs, and the Argo objects are manifests in `k8s/devops`.

Revisit when: the warm p95 of `devops-cli-noop` is more than 30 seconds, a burst of Workflows gets a 429 or 5xx answer from the API server, or Argo Workflows has no release for 365 days.

Exit cost: the commands, their exit codes, `due_jobs` and the Valkey keys stay. A replacement changes the launcher seam, the 9 Argo objects, the Workflow egress policy and ConfigMap `roadmap-limits` of `k8s/devops`, and the controller release of the environment.

## More Information

- [ADR 0049](0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md): the units, `due_jobs`, the semaphores, and the engines that it rejects, such as Argo Events.
- [ADR 0008](0008-argo-workflows-run-the-roadmap-jobs-after-a-measured-go.md) and #1535: the first evaluation and the measured go.
- [The roadmap jobs](../roadmap/jobs.md): the parts of a unit. [k8s/README.md](../../k8s/README.md#argo-workflows): the fields of controller v4 and the no-op measurement.
- `k8s/argo-workflows/` of dan-petty/homelab: the chart values, the controller Role and the read-only server account.

## Status History

- 2026-12-06: Fact out of date: the `argo-lint` hook and the admission policy `workflowtemplate-required-fields` check the Argo objects (#8539).
