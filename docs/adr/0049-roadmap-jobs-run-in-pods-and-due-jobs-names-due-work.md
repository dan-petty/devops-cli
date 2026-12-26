---
status: accepted
date: 2026-12-03
decision-makers: [owner]
issue: 5502
tracker: 5482
supersedes: ["0021"]
amends: ["0009"]
amended-by: ["0057"]
body-hash: 13d1d5d829bf78bdfcebf59ebd0c8e93c8f79848932cc552352f665043e334e7
---

# Roadmap jobs run in pods, and due_jobs names due work

## Context and Problem Statement

From 2026-11-07 to 2026-11-11, 53 of 71 restarts of the Service stopped a stage round. ADR 0021 moved each roadmap job into a pod of its own on Argo Workflows, with due marks between the jobs. The pipeline split that the owner approved on 2026-11-13 (tracker #5482) removes every due mark, because two paths could act on one plan head. With ADR 0047 and ADR 0048, it supersedes ADR 0021.

## Decision Drivers

- A release or a ConfigMap edit stops no model round.
- One source says what is due, so two paths never act on one head.

## Considered Options

- **Pods on Argo Workflows, with one pure `due_jobs` function**: chosen.
- **Due marks between jobs**: rejected, because two paths then decide what is due.
- **A Valkey stream as the trigger queue**: rejected, because the sweep finds each lost trigger within 5 minutes.
- **A longer drain of the Service**: rejected, because a round runs up to 109 minutes.
- **DBOS durable workflows**: rejected, because the work stays in the Service pod.
- **Plain Jobs with Valkey locks and slots**: rejected, because the engine gives queues and retries with no code of ours.
- **Argo Events or Tekton Triggers**: rejected, because each is a second receiver.
- **WorkflowEventBinding**: rejected, because it needs argo-server with a public route.
- **KEDA or Kueue**: rejected, because they duplicate the semaphores.
- **GitHub Actions or gh-aw as the engine**: rejected, because a hosted runner reaches no cluster service.
- **DAG chains between jobs**: rejected, because a DAG task does not hold the unit name.
- **Names as the only unit guard**: rejected, because a new plan key gives a new name.
- **The poll as a timer in the router**: rejected, because two router replicas poll two times.
- **A unit for each job on each tick**: rejected, because that makes about 2,300 pods a day.
- **`templateReferencing: Secure`**: rejected, because each release fails the running Workflows.
- **A pre-pull DaemonSet**: rejected, because it moves about 50 GB a day.
- **An Alertmanager route for incidents**: rejected, because it adds a credential.
- **A commit status for verdicts**: rejected, because the App has no permission for it.
- **A PriorityClass for P0 work**: rejected, because a P0 from inheritance gets order only.
- **A review check run**: deferred until the review unit reaches 80 % precision on 30 pull requests.
- **A `-n` branch suffix**: added with `roadmap.<job>.branch_runs` and the judge step (#5533).

## Decision Outcome

Chosen option: "Pods on Argo Workflows, with one pure `due_jobs` function", because a pod lives through a Service release, and one function gives one answer.

### Due work

- `due_jobs(subject)` is one pure function. It reads the labels, the record block, the pull request facts and the unit list, and names each due job. The sweep, the router and `devops roadmap explain` call it. No job writes a due mark.
- The Service keeps only the webhook router (ADR 0009), `/metrics` and the read-only API (ADR 0029).
- For an event with a scoped update, the router creates the intake unit of that issue. For another subscribed event, it creates a sweep of that repository.
- During a hold, or after a failed create, the router creates nothing and sets no mark. The next sweep finds the work through `due_jobs`, within 5 minutes. The router records a delivery id only after the create succeeds or gets 409.

### Units

- Only the router and the sweep create units, and no unit creates another unit. A CronWorkflow is not a unit.
- One unit for each item: the creator lists the units by their labels, a mutex for each item stops a second pod, and a name fixed by the input makes a repeated create get 409.
- A unit judges its item again at its start, writes only its own keys and marked comments, and reads its marker first. GitHub state is the first marker.
- Only the sweep writes the last success of a job, and it deletes a failed unit when the failure ledger allows a retry. A killed attempt is `evicted` (3 free on each head), `deadline` or `oom`.
- Argo Workflows is the engine (ADR 0008), with `templateReferencing: Strict` and a retry of exit 75 only. Each pod keeps one model call in flight. The semaphores `agent`, `research`, `triage` and `steward` admit 2, 1, 1 and 1 pods.
- Each pod gets only the Secret keys of its job and a token with the permissions of its row ([`ROW_TOKEN_PERMISSIONS`](../../src/devops_cli/github/app_installation.py)). An agent pod holds no API token.

### Steps and verdicts

- A step is one command, `devops roadmap step <name>`, with one result line. It exits 0, 1 or 75, only 75 gets a retry, and `--dry-run` sends no request.
- A model verdict only flags. It never closes an item, never approves and never marks a pull request ready. `watch` makes a bot pull request a draft only on a deterministic verdict, at most 3 times. Review posts a COMMENT review.
- One Staged rule for each item, by its effort pass: continue on the plan branch, or wait for G1, never both on one head.
- Triage takes at most 5 items with no clone, and research runs just in time. Incident reads the alert state, and public issue text comes from an allowlist and `mask_secrets`.

### Consequences

- Good, because a ConfigMap edit reaches the next pod and stops no round.
- Bad, because each job must stay safe to run two times.
- Bad, because the cluster runs about 1,000 to 1,200 short pods a day.

### Confirmation

`tests/support/write_stops.py` stops a job after each GitHub write and runs it again. `tests/roadmap/test_roadmap_watch_row.py` covers `due_steps`, and #5504 adds the test of `due_jobs`. `tests/github/test_job_token_permissions.py` covers the permissions of each row.

## More Information

- The jobs and what makes each one due: [the roadmap jobs](../roadmap/jobs.md). The life of an item: [the roadmap workflow](../ROADMAP_WORKFLOW.md).

## Status History

2026-12-03: Supersedes ADR 0021 together with ADR 0047 and ADR 0048, and amends ADR 0009 (#5502).
2026-12-06: Amended by ADR 0057, section Steps and verdicts.
2026-12-10: Fact out of date: a Staged plan that names a workflow file waits for G1 whatever its effort pass (#9265).
2026-12-22: Added `roadmap.<job>.branch_runs`, parallel `<branch>-<i>` branch runs, and the checks-first judge (#5533).
2026-12-24: Fact out of date: section Units, the semaphore `agent` admits 1 pod and is the lane of the stage Workflows. The implement Workflows have the lane `implement`, which admits 1 pod (#11248).
2026-12-26: Fact out of date: section Units, the semaphore `implement` admits 2 pods, of 2 repositories (#11536).
2026-12-26: Fact out of date: section Units, the pod of a refine unit keeps up to `roadmap.refine.branch_runs` model calls in flight. A pod of each other job keeps one (#11390).
2026-12-26: Fact out of date: no job pushes a branch with a `-n` suffix. Only refine reads `branch_runs`, its proposal runs push no branch, and its container `judge` compares the proposals (#11390).
