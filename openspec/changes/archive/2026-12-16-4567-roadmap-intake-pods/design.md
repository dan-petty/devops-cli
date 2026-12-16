# Design: Run intake and scoped intake in their own pods

## Architecture

- **Engine.** Argo Workflows runs WorkflowTemplate `roadmap-intake` in namespace `devops` (ADR 0052).
- **Template.** `k8s/devops/workflowtemplate-roadmap-intake.yaml` takes the parameters `repo` (`<owner>.<name>`, casefolded, for the mutex `intake-{{workflow.parameters.repo}}`), `repo_path` (`<owner>/<name>`, casefolded, for `--repo` and the token scope), `owner`, `name` and `item`. It sets `activeDeadlineSeconds: 900`, the semaphore `triage` of ConfigMap `roadmap-limits`, `command: [devops]`, `ttlStrategy.secondsAfterSuccess: 600` and a retry on exit code 75 only. The entry template runs `intake-scoped` when `item` is not empty and `intake-batch` when it is.
- **Step.** `devops roadmap step intake` runs in one process with no clone. A batch pass decides at most `DEFAULT_ROADMAP_INTAKE_LIMIT` candidates and runs the premise step. A scoped pass (`--item <n>`) decides that issue, merges its entry into the intake record, keeps every other entry, and writes no last success, no `refine_due` stamp and no due key. A batch and a scoped pass of one repository hold the same mutex, so they never write the record at the same time.
- **Router.** For an `issues` `opened`, `edited` or `reopened` delivery of a managed repository, the roadmap consumer calls `submit_scoped_intake`. The route runs `_route` in a worker thread (`run_in_threadpool`), so the Kubernetes create never stops the event loop that answers the probes and the other deliveries. The create has a connect bound of 5 s and a read bound of 10 s (`_REQUEST_TIMEOUT` in `src/devops_cli/k8s/cluster_job_api.py`), and a normal create takes milliseconds, so the unit exists within the 15 s of the issue. An API server that is slow to the bounds gives 500 after up to 15 s, which GitHub shows as a failed delivery (its timeout is 10 s). The delivery id is not recorded then, and the sweep finds the work within 5 minutes.
- **Hold.** The hold is the maintenance pause, the key `roadmap:pause`. The router thread is in no Service poll round, so `is_service_poll_paused` is false there. `submit_scoped_intake` reads `read_maintenance_pause` itself, creates nothing, and the router answers 200 `paused` and records no delivery id.
- **Delivery id.** The router records the id of a delivery after the target returns. A raise gives 500 and no id. A 409 is a return (`existed`), so it records the id.
- **Sweep.** `_run_intake_adapter` asks `_intake_due` and submits the batch unit through `submit_batch_intake`, which first deletes an ended unit of the same name, so a unit that reached its deadline runs again. The round runs the row only when the failure ledger does not suspend it, so the ledger decides whether a retry is allowed. The row `intake` has no lane. It runs after `retitle` in the lane of `retitle`, and no lane is named `intake`.
- **Shared queue.** `enqueue_scoped` and `_pending_scoped` stay. Four scoped updates of ADR 0077 still use them: `watch` (the `pull_request`, review and `check_suite` events), `release_comments` (`release`), and `implement` and `refine` (`issue_comment`), from `SCOPED_UPDATES` and `scoped_update_of` (`src/devops_cli/roadmap/run.py:829-836`). The queue is `RepoWorker._pending_scoped` and `ServiceManager.enqueue_scoped` (`src/devops_cli/server/service.py:472`, `:525`, `:1309`), and the router calls it at `src/devops_cli/server/routes/webhooks.py:534`. The body of the issue asks to remove them, and its last refine block, which governs, asks to keep them until #4568 and #4574.

## One container, not three phases

ADR 0061 asks for the phases `prepare`, `agent` and `publish`, each in its own container, only "for a roadmap step whose agent has a shell". Its reason is that the shell of an agent must not run next to a GitHub credential. `workflowtemplate-roadmap-alternatives.yaml` and `-resolve.yaml` follow it: their `agent` container holds the model key and no App key, and `prepare` and `publish` hold the App key. `-split.yaml` and `-brain.yaml` run one container with the model key and the App key, because their model calls have no shell.

Decision: `roadmap-intake` keeps one container that holds the model key and the App key, as `-split` and `-brain` do. The proof that no call of the step has a shell or a tool:

- The proposal of intake, which also holds the title summary of #5507, is `chat_structured` of the model client (`src/devops_cli/roadmap/intake/intake_model.py:206`, `:305`). It returns a typed object and takes no tool.
- The optional Jev proposal calls `build_agent(decider, output_type=..., settings=..., request_type="intake", name="intake_jev")` with no `tools`, `toolsets` or `capabilities` (`src/devops_cli/roadmap/intake/intake_jev.py:369`). The default of each is empty (`src/devops_cli/ai/client/factory.py:337-340`).
- The premise verdict calls `decide(req, ..., output_type=point.output_type)` (`src/devops_cli/roadmap/steps/premise.py:392`), which is a decision question. The premise rules are code.

The model reads issue text as data and returns typed output. It cannot run a command, read a file or reach a credential, so a split would add a pod shape and two more containers with no boundary to protect. The check of the shape is the admission policy `roadmap-service-workflows` (it admits only `workflowTemplateRef` and `arguments`, so the shape of the template is the template's) and `kube-linter`. The template names this decision in a comment. When a call of the step gets a tool, the step moves to the three phases in the same change.

The box of the issue "After #5506 merges, the unit uses the two-container template" is ticked on this basis. #5506 is closed, and ADR 0061 holds the rule that decides it.

## Checks of the cluster objects

- **Admission.** `roadmap-service-workflows` admits a Workflow with `workflowTemplateRef` and `arguments` only. `roadmap-service-jobs` matches Jobs, not Workflows. The unit has no other field.
- **Network.** The template keeps the label `app.kubernetes.io/name: devops-cli-job`, which the network policies of the stack admit, and `valkey-client: "true"`, which admits the pod to `valkey-roadmap` through `valkey-ingress`.
- **Valkey ACL.** The pod uses the user `sweep`: `~roadmap:v1:intake:*`, `~roadmap:v1:failures:*`, `~roadmap:v1:limits:*` and `%R~roadmap:pause` (`ROADMAP_STATE_VALKEY_ACL_TEMPLATE` in `src/devops_cli/k8s/cluster_secrets.py`). The router user holds `~roadmap:pause` and `~roadmap:v1:delivery:*`.
- **Semaphore.** `rg -n triage k8s/devops/configmap-roadmap-limits.yaml` gives `triage: "1"`.

## Decisions

- **`when` quotes the parameter.** `'{{workflow.parameters.item}}' != ''`, as `workflowtemplate-project-review.yaml` does for its `window`. A batch pass gives an empty `item`, and an unquoted empty value leaves the expression ` != ''`, which is not a valid expression. The proof is the live check below, because no test asserts a value of a manifest (#6060).
- **Short TTL after a success.** The unit name comes from the repository and the issue, so an ended unit still holds the name and an edit of the same issue gets 409 until the TTL ends. `secondsAfterSuccess: 600` keeps that window short. A failed unit stays 8 days for its logs, and the sweep deletes it when a retry is allowed.
- **The row `intake` rides in the lane of `retitle`.** The row submits a unit and calls no model, so it needs no lane of its own. The lane of a row that holds `intake` reads the issue listing from the snapshot file `listing` and reports `idle` (`triage` in `service_jobs`, `src/devops_cli/roadmap/run.py:2716`), so the lane of `retitle` now does both, and no other lane writes that file.
- **Each pass reads the whole listing.** The pod has an `emptyDir` and no volume, and `devops roadmap step intake` opens its store with no snapshot (`get_roadmap_store(target)` gives `FULL_LISTING`). The issue names this cost: about 240 pods a day, each with cold GitHub reads. The cost of a read is the pages of the open and closed issues of one repository, inside the budget of the row token. A snapshot in the pod would need a volume or the shared tier, and that is a change of its own.
- **An edit wakes no lane.** An `issues` `edited` delivery no longer wakes the other lanes. The wake followed the scoped update that ran before. The delivery makes a unit, and `refine` and `retitle` find an edit at the next sweep through their own rules (`batch_keys`, due rules and intervals).
- **The urgent wake.** The intake unit reports no placement to the Service, so the key `urgent_placed` is not set by intake. The alternatives row takes a new P0 or P1 item at its backlog interval (20 minutes in the cluster). The key stays for any scoped update that reports a placement.
- **A record with no newest issue.** A scoped pass keeps the newest issue as it was, so a repository with only scoped passes holds a record with none. `_intake_due` makes the first batch pass due for a row that never succeeded, when the repository has an issue.
- **The record of ADRs.** The change writes ADR 0077, which supersedes ADR 0009 and ADR 0017 and restates the rules that stay in force (#5233; the comment of 2026-12-04 on #4574 asks for one record that replaces both). ADR 0049 only amends ADR 0009 (`amends: ["0009"]`, and line 55 still cites it as the router in force) and does not touch ADR 0017, so no record holds the supersession yet. ADR 0077 follows ADR 0049 lines 54-57: the router creates the intake unit, creates nothing during a hold or after a failed create, and records a delivery id only after a create that succeeds or gets 409. Citations of ADR 0017 in `src/`, `tests/` and `docs/` name ADR 0077, as `tests/invariants/test_adr_superseded_citations.py` requires.

## Rejected alternatives

- **Three phases for the intake unit.** Rejected, because no call of the step has a shell or a tool (the proof above), and ADR 0061 asks for the phases only for a step whose agent has a shell. It would add two containers and a run folder to a step that runs a typed completion.
- **A due mark for each delivery.** Rejected, because ADR 0049 removes every due mark: one source, `due_jobs`, says what is due (`docs/adr/0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md:27`, `:54`).
- **Argo Events or WorkflowEventBinding as the receiver.** Rejected by ADR 0049:32-33: each is a second receiver, and WorkflowEventBinding needs argo-server with a public route.
- **A Valkey stream as the queue of deliveries.** Rejected by ADR 0049:28: the sweep finds each lost delivery within 5 minutes.
- **Removing `enqueue_scoped` and `_pending_scoped` now.** Rejected, because `rg -n "enqueue_scoped|_pending_scoped" src` finds the four other scoped updates that use them (`service.py:472`, `:525`, `:1309` and `webhooks.py`). #4568 and #4574 retire them.
- **Making the create asynchronous in the router (a queue thread).** Rejected, because a queue in memory is what this change removes: a rollout drops it.
- **Keeping a gate in the sweep for a failed unit (`failures` argument of `submit_batch_intake`).** Rejected, because the round already skips a row that the ledger suspends, so a second gate in the submitter would decide the same thing twice.

## Open items

- The live proof is a check after the release: the `when` of the template with an empty `item`, the delivery-to-unit time against 15 s, and the delivery-to-decision p50 against 60 s.
