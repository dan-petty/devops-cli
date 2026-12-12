# Design

## Context

See `proposal.md` - Why for the problem and the evidence that the pause reaches no scheduled run.

The pause key already has everything the gate needs: `devops roadmap pause --until` writes `roadmap:pause` with a TTL that ends at the named time, `devops roadmap resume` unlinks it, and `read_maintenance_pause()` (`src/devops_cli/roadmap/pause.py:83-104`) reads it softly for the Service poll round. What is missing is a read that a scheduled pod can make and trust, and a path from that pod to the store.

Three constraints shape the approach.

- `read_maintenance_pause()` returns `None` for no tier, for a miss and for a failed read, so it cannot tell "no pause" from "the store does not answer". `ValkeyCacheTier.get_with_ttl()` (`src/devops_cli/valkey/cache.py:127-139`) gives `None` only for a failed read or an open breaker, and `(None, -2)` for a missing key.
- The six scheduled templates `roadmap-resolve`, `roadmap-split`, `roadmap-docs`, `roadmap-usage-errors`, `grade-check` and `project-review` carry no `valkey-client: "true"` label and no roadmap state user or password, so their pods reach no store. `roadmap-brain` has all three, but the user `brain` holds no pattern for `roadmap:pause` (`src/devops_cli/k8s/cluster_secrets.py:94-95`).
- A pod whose user may not read the key gets `NOPERM`, which the tier reports as a failed read, so a pod that runs before the ACL push would exit 75 until the ACL is live.

## Goals / Non-Goals

**Goals:**

- A scheduled run of the eight commands stops before any GitHub request or model call while `roadmap:pause` is in force, and the Argo step ends `Succeeded`.
- A manual run of the same command keeps its behavior.
- A store that does not answer fails closed with exit 75, so Argo retries the step.
- The scheduled pods reach the pause key as the least privileged user that can read it, over the existing NetworkPolicy.

**Non-Goals:**

- No new key, no new state, no change to `devops roadmap pause` or `devops roadmap resume` beyond their help text.
- No gate on the Service submit path of #6594, which #7820 covers.
- No pause check in `roadmap eval funnel`: no CronWorkflow starts it (see `proposal.md` - Feasibility).
- No change to the Service pod: it sends `router` with key `router` of Secret `valkey-roadmap-auth` (`k8s/devops/roadmap-service/deployment.yaml:134-139`), and the Service gate keeps its soft read.
- No change to the ingress policy `valkey-ingress-roadmap` or to `valkey-roadmap-client-egress`; the label is the switch.

## Decisions

### 1. An opt-in option, not a check at command entry

Each of the eight commands takes `--skip-if-paused`, declared once as an `Annotated` alias in `src/devops_cli/commands/roadmap_shared.py` beside `RepoOption`, and a guard `_skip_scheduled_run_if_paused(enabled)` in the same module runs the check. A command without the option does no store read and behaves as it does today.

Rejected: a check at command entry. It stops manual CLI runs, which the #7454 design keeps unblocked: "leaving manual CLI runs unblocked" (`openspec/changes/archive/2026-11-29-7454-service-pause-window/design.md:6`), and `is_service_poll_paused()` returns `False` outside a poll round on purpose (`src/devops_cli/roadmap/pause.py:124-130`).

Rejected: the existing `is_service_poll_paused()` as the gate. A scheduled pod is never in a poll round, so the call always gives `False`.

### 2. A strict read next to `read_maintenance_pause()`

`read_pause_for_scheduled_run(*, now=None, tier=None) -> datetime | None` in `src/devops_cli/roadmap/pause.py`:

- takes the tier from the argument or `roadmap_state_tier()`, and raises `SharedStateUnavailableError(MESSAGES.serve.shared_state_unconfigured)` when neither gives one, whose message names `roadmap.state.url`;
- calls `get_with_ttl(CONST_ROADMAP_PAUSE_KEY)` and raises `SharedStateUnavailableError(MESSAGES.serve.pause_unread)` when it gives `None`, a new message whose text names `roadmap.state` and `roadmap:pause`;
- returns `None` when the value is absent (`raw is None`, as for `(None, -2)`) and when the value parses to an end time that has passed, and the parsed end time otherwise;
- shares the value parsing with `read_maintenance_pause()` through a small helper, so the two reads cannot drift.

`SharedStateUnavailableError` carries `exit_code = CONST_EXIT_TEMPFAIL` (75) and `error_code = SHARED_STATE_UNAVAILABLE` (`src/devops_cli/exceptions/roadmap.py:61-62`), which is the fail-closed contract of ADR 0047 (`docs/adr/0047-valkey-keys-are-coordination-keys-or-cache-keys.md:46`).

Rejected: `read_maintenance_pause()`. It fails soft, so a store outage would run the job with no check, which this item exists to prevent (`src/devops_cli/roadmap/pause.py:89-92`).

Rejected: `RoadmapRunError` from `_require_tier()`. It keeps the base exit code 1, so Argo would not retry it (`src/devops_cli/exceptions/base.py:47-48`).

### 3. A pause ends the step with exit 0 and the end time

The guard prints `MESSAGES.roadmap.scheduled_run_paused` with the end time formatted by `format_utc_iso()` and raises `typer.Exit(0)`. The step ends `Succeeded`, the Workflow ends `Succeeded`, and no new state records the skip. The TTL of the key and `devops roadmap resume` stay the only ways the pause ends.

Rejected: exit 75 while a pause is in force. Argo would retry the step three times and end the Workflow `Failed`, which reports a pause as a defect (`k8s/devops/workflowtemplate-roadmap-resolve.yaml:58-60`).

Rejected: CronWorkflow `spec.suspend`. It has no end time, and each window needs a live or a git config change; the repository sends live config changes through git (owner decision 2026-11-16) and `roadmap:pause` ends by its TTL. Rejected: `when`, whose expression sees only Argo variables (`https://argo-workflows.readthedocs.io/en/latest/cron-workflows/`).

### 4. The guard runs after the dry-run branch and before the work

In `resolve_cmd`, `split_cmd`, `docs_audit_cmd`, `pages_health_cmd`, `usage_errors_cmd`, `grade_check_cmd` and `due_cmd` (`roadmap review due`, which reads GitHub in `collect_due_reviews()` and calls a model in `execute_due_review()`) the guard runs after the `--dry-run` branch and before the `try` block of the four step commands, whose `except DevOpsCLIError` reports the error and exits 1 (`src/devops_cli/commands/roadmap_step_docs_audit.py:71-80`), so the exit 75 reaches the CLI wrapper. In `brain_daily_cmd` the flag goes into `_execute_brain_task()` and the guard runs after its dry-run branch and before `open_brain_tiers()`.

A `--dry-run` with the option therefore contacts no store: a dry run sends no GitHub request and calls no model, so it has no work for the pause to stop. The scheduled templates pass no `--dry-run`.

### 5. The label and the existing NetworkPolicy, not a new policy

The six templates that lack the label get `valkey-client: "true"` on the pod (`spec.podMetadata.labels` and the labels of the template that runs the command, as `k8s/devops/workflowtemplate-roadmap-brain.yaml:43-50,64-67` does; in `project-review` only the labels of the `due-review` template, so the on-demand `version-review` pod stays as it is), `DEVOPS_CLI_ROADMAP_STATE_USER: agent` and `DEVOPS_CLI_ROADMAP_STATE_PASSWORD` from key `agent` of Secret `valkey-roadmap-auth`. `valkey-roadmap-client-egress` already selects that label and admits TCP 6379 to the pods with `app.kubernetes.io/name: valkey` (`k8s/devops/networkpolicy.yaml:159-178`), and `valkey-ingress-roadmap` admits the label from namespace `devops` (`docs/CLUSTER.md:363`). NetworkPolicy `project-review` (`k8s/devops/networkpolicy-project-review.yaml`) gives its pods egress to `monitoring` and `logging` only, and `grade-check-loki-egress` (`k8s/devops/networkpolicy-grade-check.yaml`) gives the `grade-check` pods egress to Loki and Prometheus only. Egress policies add up, so each pod keeps its egress and gains TCP 6379 to the store.

Rejected: a new NetworkPolicy for the roadmap components. It would repeat the rule that the label already selects, and it is wider than the ingress rule unless it repeats it exactly.

Rejected: opening egress to the store from the namespace. It gives more network access than the read of one key needs.

### 6. `agent` for the seven read-only commands, `brain` for the brain daily run

`roadmap resolve`, `roadmap split`, `roadmap step docs-audit`, `roadmap step pages-health`, `roadmap step usage-errors`, `roadmap step grade-check` and `roadmap review due` send `agent`, which reads `roadmap:v1:brain-*` and now `roadmap:pause` and writes no key. `roadmap brain daily` keeps `brain`, which writes `roadmap:v1:brain-*` and now reads `roadmap:pause` only. Both users get `%R~roadmap:pause`, a read selector, so neither writes the pause.

Rejected: `sweep`. #4563 gives `sweep` to Jobs that use the shared request windows, and these pods do not use them yet.

Rejected: `router`. It writes the pause and every other coordination key, which a read does not need.

Rejected: `agent` for `roadmap brain daily`. `agent` holds no write on `roadmap:v1:brain-*`, and the daily run writes the judge results (`openspec/specs/project-brain/upkeep/spec.md` - The roadmap-brain pod reaches its stores).

The side effect is intended and recorded: the six pods now send `agent` with the password of that user, so the brain digest read that gave a miss under the ConfigMap user `router`, whose password the pod does not hold, now succeeds. `agent` reads only `roadmap:v1:brain-*` and `roadmap:pause`, so it writes nothing.

### 7. Eight commands and seven templates, and the runs left out

The issue body lists five CronWorkflows; the refine of the issue adds `roadmap-usage-errors` (`k8s/devops/cronworkflow-roadmap-usage-errors.yaml:13-14`, schedule `30 5 * * *`), and this change covers it. CronWorkflow `project-review` (schedule `7 * * * *`, #9412) came after the issue was written: its command `roadmap review due --run` calls a model (`src/devops_cli/roadmap/project_review/narrative.py:368`), so the change covers it. CronWorkflow `grade-check` (schedule `15 5 * * *`, #5173) writes to GitHub and calls the intake model for each issue it files (`src/devops_cli/roadmap/steps/grade_check.py:929-930` runs `_file_via_intake()`, `src/devops_cli/roadmap/finding_issues.py:689-690` builds `build_intake_model()`, and `src/devops_cli/roadmap/intake/intake.py:1489,1540` call `embed()` and `propose()`, which `src/devops_cli/roadmap/intake/intake_model.py:271-300` sends to the gateway), so the change covers it: a window that holds 05:15 UTC would otherwise get a model call and GitHub writes from a scheduled roadmap pod. The seven scheduled templates are `roadmap-resolve`, `roadmap-split`, `roadmap-docs`, `roadmap-brain`, `roadmap-usage-errors`, `grade-check` and `project-review`. `roadmap-funnel` stays without the option and the label: no CronWorkflow starts it, and its command is `roadmap eval funnel`.

The change leaves out these scheduled runs, each for a reason that a command shows:

- `infra-drift`, `github-settings-drift` and `rag-ingest`: they start `infra drift`, `tf drift-stacks` and `ai rag ingest`, which are no `devops roadmap` command.
- CronJob `roadmap-incident` (`roadmap step incident --confirm`, every 10 minutes): ADR 0069 makes it independent of `valkey-roadmap` on purpose, and its pod has no model key (`k8s/devops/cronjob-roadmap-incident.yaml:7-9`). An incident responder must run in a maintenance window.
- CronJob `research-sweep` (`devops research sweep`): it calls a model but is no roadmap command, and #8979 names the roadmap runs. The item is a follow-up of its own.

### 8. The ACL record again, with a new scenario

`ROADMAP_STATE_VALKEY_ACL_TEMPLATE` gains `%R~roadmap:pause` in the `agent` and `brain` lines, and its comment says so. The record `tests/fixtures/valkey/recorded_acl_exchanges.json` holds the SHA-256 of the template, so it is recorded again from a new, empty `valkey-server` with the new aclfile (`tests/support/valkey_recording.py:43-53`). A new scenario `agent_reads_the_pause` reads the pause value and its TTL as `agent`, is refused a write of the key, and is replayed offline by `tests/valkey/test_roadmap_state_acl_contract.py`.

Rejected: an assertion of the template text alone. The template is the source of a config file; the record proves that a real server applies the selector as intended, which is how the repository already proves `sweep` and `router` (`tests/valkey/test_roadmap_state_acl_contract.py:105-120`).

### 9. The ACL push before the merge, by an agent, with `--rotate`

`users.acl` is a derived row of `devops/valkey-roadmap-auth`, built from the five passwords of the same push (`src/devops_cli/k8s/cluster_secrets.py:628-668`). Its live value differs after the template change, so the push runs with `--rotate`, which turns `differs` into `rotated` (`src/devops_cli/k8s/secret_push.py:409`, and the `ROTATE_HINT` at `:86`). The push prints no value and generates nothing, so it is an agent step of `SECURITY.md` (Credential rotation: the value stays hidden from every agent). It restarts `deployment/valkey-roadmap` and `deployment/roadmap-service`, the two workloads of the row (`src/devops_cli/k8s/cluster_secrets.py:664-667`), which read their password at start.

Rejected: a person's push. No typed value is involved, and no agent sees a value, so `SECURITY.md` leaves nothing to a person here.

The order is a requirement of the rollout: a pod that starts before the push gets `NOPERM` on `roadmap:pause`, which the strict read reports as a failed read and exit 75. The push runs before the merge, so it is live before the release deploys the new templates.

## Risks / Trade-offs

- **A pause that outlasts the Argo retries.** A store outage gives exit 75, and Argo retries three times; a longer outage fails the run. The next cron time runs again, and the pause is still in force. Mitigation: none in this change; a lost scheduled run during a store outage is the fail-closed behavior ADR 0047 asks for.
- **A run that a pause skipped looks like a run that worked.** The Workflow ends `Succeeded` and the history holds no record of the pause. Mitigation: the step log names the pause end time, and the pause itself is in `valkey-roadmap` with its TTL.
- **The ACL push restarts the store and the Service before the merge.** Mitigation: the store keeps its append-only file, so the pause key and the sentinel survive the restart; the push runs once, with the same five passwords, so no client changes user.
- **The six pods read the brain digest where they read a miss before.** Mitigation: `agent` holds read-only patterns, so the wider behavior is a read of data the digest is meant to give, and it writes nothing.
- **A wrong user or key in a template exits 75 on every scheduled run.** Mitigation: `uv run devops k8s lint k8s/devops` and the live `argo -n devops submit --from cronwf/roadmap-resolve` check of the tasks catch it before the other seven schedules run.

## Migration Plan

1. Land the strict read, the option and the eight commands, with their tests.
2. Land the seven templates, the ACL template and the record again, and the documents.
3. Push `devops/valkey-roadmap-auth` with `--rotate` from the branch and wait for both rollouts, before the merge.
4. Merge, then release: the new templates deploy with the label, the user and the option, and the ACL is already live.
5. Rollback: revert the templates and the option. A reverted pod starts with no pause read and runs as it does today; the pause key, its TTL and `devops roadmap resume` are untouched, and the ACL pattern is harmless when no manifest reads it. No data migration is needed.
